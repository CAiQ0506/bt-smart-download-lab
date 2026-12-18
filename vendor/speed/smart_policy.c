#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "smart_policy.h"
#include "parse_metafile.h"
#include "message.h"
#include "data.h"

#define CAP 64
#define SLICE 16384
extern Bitmap *bitmap;
extern Peer *peer_head;
extern int download_piece_num;
SmartConfig smart_config = { .mode=SMART_ADAPTIVE, .threads=2, .auto_threads=1,
    .regular=4, .auto_regular=1, .optimistic=1, .priorities=1, .exploration=1,
    .speed_adaptive=1, .download_peers=24, .active_blocks=48, .inflight_slices=512,
    .piece_strategy=3, .slice_strategy=0, .max_peer_jobs=8, .thread_epoch=0.8, .choke_epoch=10.0, .seed_seconds=0, .stall_seconds=6, .seed=17 };

#define JOBS 8
typedef struct {
    int piece,next,pending;
    unsigned char *received;
    double *sent_at;
} PieceJob;
typedef struct {
    Peer *peer; PieceJob jobs[JOBS];
    int pending,rejected,regular,probe,allowed,cursor;
    unsigned int down,up,transmitted;
    double rate,upload_rate,rtt,last_payload,last_probe;
} Source;

typedef struct {
    int values[8], count, current, samples[8];
    double value[8], next;
} Learner;
struct SmartPolicy {
    Source sources[CAP];
    int count, slices, *owner, *priority;
    int file_count, *file_first, *file_last;
    unsigned char *done;
    double start, last, last_choke, verified_bytes, previous_verified;
    double previous_up, previous_down;
    int slots, workers, last_complete;
    int *copies,peer_target,block_target,slice_target,piece_mode,slice_mode;
    int arm,arm_samples[6],decisions,baseline_slots;
    double arm_value[6],arm_next,arm_verified,arm_time;
    uint32_t rng;
    Learner threads, regular;
};
SmartPolicy *smart_policy;

double smart_clock(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t);
    return t.tv_sec+t.tv_nsec/1e9;
}
static unsigned random_next(SmartPolicy *p) {
    uint32_t x=p->rng; x^=x<<13; x^=x>>17; x^=x<<5;
    return p->rng=x;
}
static Source *source_of(Peer *peer) {
    if (!smart_policy) return NULL;
    for (int i=0;i<smart_policy->count;i++)
        if (smart_policy->sources[i].peer==peer) return &smart_policy->sources[i];
    return NULL;
}
int smart_overlap_priority(long long begin, long long end,
                           const long long *ends, const int *priorities, int count) {
    int answer=1; long long start=0;
    if(end<=begin)return answer;
    for(int i=0;i<count;i++) {
        if (ends[i]>start && end>start && begin<ends[i] && priorities[i]>answer) answer=priorities[i];
        start=ends[i];
    }
    return answer;
}
int smart_priority_of_piece(int piece) {
    return smart_policy && piece>=0 && piece<bitmap->valid_length ? smart_policy->priority[piece] : 1;
}
static int load_priorities(SmartPolicy *p) {
    int count=0;
    for(Files *f=files_head;f;f=f->next) count++;
    if(!multi_file) count=1;
    long long *ends=calloc((size_t)count,sizeof(*ends));
    int *values=calloc((size_t)count,sizeof(*values));
    char **names=calloc((size_t)count,sizeof(*names));
    if(!ends || !values || !names) { free(ends);free(values);free(names);return -1; }
    Files *f=files_head; long long end=0;
    p->file_count=count;
    p->file_first=calloc((size_t)count,sizeof(int));p->file_last=calloc((size_t)count,sizeof(int));
    if(!p->file_first||!p->file_last){free(ends);free(values);free(names);return -1;}
    for(int i=0;i<count;i++) {
        p->file_first[i]=(int)(end/piece_length);
        long long length=multi_file?f->length:file_length;
        end+=length;ends[i]=end;values[i]=1;
        p->file_last[i]=length>0?(int)((end-1)/piece_length):p->file_first[i]-1;
        names[i]=multi_file?f->path:file_name;
        if(f)f=f->next;
    }
    int result=0;
    if(smart_config.priority_path) {
        FILE *input=fopen(smart_config.priority_path,"r");
        if(!input) {perror("priority file");result=-1;}
        else {
            char line[4096];
            while(fgets(line,sizeof(line),input)) {
                if(line[0]=='#'||line[0]=='\n')continue;
                char *tab=strchr(line,'\t'), *stop;
                if(!tab) {result=-1;break;}
                *tab++=0; long value=strtol(line,&stop,10);
                tab[strcspn(tab,"\r\n")]=0;
                if(*stop || value<1 || value>7 || !*tab){result=-1;break;}
                int found=0;
                for(int i=0;i<count;i++) {
                    const char *name=names[i];
                    if(!strcmp(name,tab)||
                       (multi_file && !strncmp(name,file_name,strlen(file_name)) &&
                        name[strlen(file_name)]=='/' && !strcmp(name+strlen(file_name)+1,tab))) {
                        values[i]=(int)value;found=1;
                    }
                }
                if(!found){fprintf(stderr,"Unknown priority path: %s\n",tab);result=-1;break;}
            }
            fclose(input);
        }
    }
    for(int i=0;i<bitmap->valid_length;i++)
        p->priority[i]=smart_config.priorities ? smart_overlap_priority((long long)i*piece_length,
                         (long long)(i+1)*piece_length,ends,values,count):1;
    free(ends);free(values);free(names);return result;
}
/* Python performs portable MLP inference; this validated interface imports its
 * predicted rewards into the existing online learner. Actual observations
 * subsequently update the estimates; no predicted value is logged as a test.
 */
static int load_neural_priors(SmartPolicy *p) {
    if(!smart_config.neural_prior_path)return 0;
    FILE *input=fopen(smart_config.neural_prior_path,"r");
    if(!input){perror("neural priors");return -1;}
    Learner threads={.next=p->threads.next},regular={.next=p->regular.next};
    char line[256];int result=0;
    while(fgets(line,sizeof(line),input)) {
        if(line[0]=='#'||line[0]=='\n')continue;
        char kind[16],extra;int value;double reward;
        if(sscanf(line,"%15s %d %lf %c",kind,&value,&reward,&extra)!=3||
           !isfinite(reward)||reward<0||reward>1e12){result=-1;break;}
        Learner *a=!strcmp(kind,"threads")?&threads:!strcmp(kind,"regular")?&regular:NULL;
        int allowed=!strcmp(kind,"threads")?(value==1||value==2||value==4||value==8||value==12||value==16):value>=1&&value<=32;
        if(!a||!allowed||a->count>=8||(a->count&&value<=a->values[a->count-1])){result=-1;break;}
        int i=a->count++;a->values[i]=value;a->value[i]=reward;a->samples[i]=1;
        printf("SMART_NEURAL_PRIOR %s %d %.3f\n",kind,value,reward);
    }
    if(ferror(input))result=-1;
    fclose(input);
    if(result||(!threads.count&&!regular.count)){fprintf(stderr,"Invalid neural prior file\n");return -1;}
    Learner *loaded[2]={&threads,&regular};Learner *destination[2]={&p->threads,&p->regular};
    for(int n=0;n<2;n++) {
        Learner *a=loaded[n];if(!a->count)continue;
        double maximum=0;
        for(int i=0;i<a->count;i++)if(a->value[i]>maximum)maximum=a->value[i];
        for(int i=0;i<a->count;i++)if(a->value[i]>=maximum){a->current=i;break;}
        *destination[n]=*a;
    }
    if(threads.count&&smart_config.auto_threads)p->workers=p->threads.values[p->threads.current];
    if(regular.count&&smart_config.auto_regular)p->slots=p->regular.values[p->regular.current];
    return 0;
}
int smart_init(void) {
    SmartPolicy *p=calloc(1,sizeof(*p)); if(!p)return -1;
    smart_policy=p; p->slices=(piece_length+SLICE-1)/SLICE;
    p->copies=calloc((size_t)bitmap->valid_length,sizeof(int));
    p->owner=malloc((size_t)bitmap->valid_length*sizeof(int));
    p->priority=malloc((size_t)bitmap->valid_length*sizeof(int));
    p->done=calloc((size_t)bitmap->valid_length,1);
    if(!p->copies||!p->owner||!p->priority||!p->done){smart_free();return -1;}
    for(int i=0;i<bitmap->valid_length;i++)p->owner[i]=-1;
    p->start=p->last=smart_clock(); p->last_choke=p->start-smart_config.choke_epoch;
    p->rng=smart_config.seed?smart_config.seed:1;
    p->threads=(Learner){.values={1,2,4,8,12,16},.count=6,.current=0,.next=p->start+smart_config.thread_epoch};
    p->regular=(Learner){.values={1,2,4,6,8},.count=5,.current=2,.next=p->start+smart_config.choke_epoch};
    p->slots=smart_config.regular;p->workers=smart_config.auto_threads?1:smart_config.threads;
    p->last_complete=download_piece_num;
    p->peer_target=smart_config.download_peers;p->block_target=smart_config.active_blocks;
    p->slice_target=smart_config.inflight_slices;p->piece_mode=smart_config.piece_strategy;
    p->slice_mode=smart_config.slice_strategy;p->baseline_slots=smart_config.regular;
    p->arm=4;p->arm_next=p->start+smart_config.thread_epoch;p->arm_time=p->start;
    if(smart_config.speed_adaptive){p->workers=smart_config.auto_threads?16:smart_config.threads;
        if(smart_config.auto_regular)p->slots=16;}
    if(load_priorities(p)||load_neural_priors(p)){smart_free();return -1;}
    return 0;
}

static void release_job(Source *s,PieceJob *j) {
    if(j->piece>=0)smart_policy->owner[j->piece]=-1;
    s->pending-=j->pending;if(s->pending<0)s->pending=0;
    free(j->received);free(j->sent_at);memset(j,0,sizeof(*j));j->piece=-1;
}
void smart_free(void) {
    SmartPolicy *p=smart_policy;if(!p)return;
    for(int i=0;i<p->count;i++)for(int j=0;j<JOBS;j++){
        free(p->sources[i].jobs[j].received);free(p->sources[i].jobs[j].sent_at);}
    free(p->copies);free(p->owner);free(p->priority);free(p->done);
    free(p->file_first);free(p->file_last);free(p);smart_policy=NULL;
}
void smart_register(Peer *peer) {
    SmartPolicy *p=smart_policy;if(!p||source_of(peer)||p->count==CAP)return;
    Source *s=&p->sources[p->count++];s->peer=peer;s->last_payload=p->start;
    for(int i=0;i<JOBS;i++)s->jobs[i].piece=-1;
}
void smart_disconnect(Peer *peer) {
    Source *s=source_of(peer);if(!s)return;
    for(int i=0;i<JOBS;i++)if(s->jobs[i].piece>=0)release_job(s,&s->jobs[i]);
    s->regular=s->probe=0;
}


void smart_received(Peer *peer,int piece,int begin,int length) {
    Source *s=source_of(peer);if(!s)return;
    double now=smart_clock();s->last_payload=now;
    for(int i=0;i<JOBS;i++) {
        PieceJob *j=&s->jobs[i];if(j->piece!=piece||begin<0||begin/SLICE>=smart_policy->slices)continue;
        int k=begin/SLICE;
        if(!j->received[k]){j->received[k]=1;if(j->pending)j->pending--;if(s->pending)s->pending--;
            double elapsed=now-j->sent_at[k];if(elapsed>0)s->rtt=s->rtt?.8*s->rtt+.2*elapsed:elapsed;}
        break;
    }
    (void)length;
}

void smart_sent(Peer *peer,unsigned int payload_bytes) {
    Source *s=source_of(peer);if(s)s->transmitted+=payload_bytes;
}

void smart_verified(int piece) {
    SmartPolicy *p=smart_policy;if(!p||piece<0||piece>=bitmap->valid_length)return;
    if(!p->done[piece]){long long left=file_length-(long long)piece*piece_length;
        p->verified_bytes+=left<piece_length?left:piece_length;p->done[piece]=1;
        printf("SMART_COMMIT %.6f %d %d\n",smart_clock()-p->start,piece,p->priority[piece]);}
    int owner=p->owner[piece];if(owner>=0){Source *s=&p->sources[owner];
        for(int i=0;i<JOBS;i++)if(s->jobs[i].piece==piece){release_job(s,&s->jobs[i]);break;}}
}
void smart_rejected(int piece) {
    SmartPolicy *p=smart_policy;if(!p||piece<0||piece>=bitmap->valid_length)return;
    int owner=p->owner[piece];if(owner>=0){Source *s=&p->sources[owner];s->rejected++;
        for(int i=0;i<JOBS;i++)if(s->jobs[i].piece==piece){release_job(s,&s->jobs[i]);break;}}
}


static int holders(int piece){return smart_policy->copies[piece];}
static int active_blocks(void){int n=0;for(int i=0;i<bitmap->valid_length;i++)n+=smart_policy->owner[i]>=0;return n;}
static int pending_slices(void){int n=0;for(int i=0;i<smart_policy->count;i++)n+=smart_policy->sources[i].pending;return n;}
static int pick_piece(Source *s) {
    SmartPolicy *p=smart_policy;int best=-1,mincopies=100000;long long shortest=INT64_MAX;
    int mode=p->piece_mode;
    if(mode==3){int lo=100000,hi=0;for(int i=0;i<bitmap->valid_length;i++) {
        if(get_bit_value(bitmap,i)==0&&p->copies[i]>0){if(p->copies[i]<lo)lo=p->copies[i];if(p->copies[i]>hi)hi=p->copies[i];}}
        mode=(lo==1||lo*2<hi)?1:2;}
    for(int i=0;i<bitmap->valid_length;i++) {
        if(p->owner[i]>=0||get_bit_value(bitmap,i)!=0||get_bit_value(&s->peer->bitmap,i)!=1)continue;
        if(mode==0)return i;
        int copies=holders(i);long long bytes=file_length-(long long)i*piece_length;if(bytes>piece_length)bytes=piece_length;
        if(best<0||(mode==1&&(copies<mincopies||(copies==mincopies&&bytes<shortest)))||
           (mode==2&&(bytes<shortest||(bytes==shortest&&copies<mincopies)))){
            best=i;mincopies=copies;shortest=bytes;}
    }
    return best;
}
static int source_eligible(Source *s) {
    SmartPolicy *p=smart_policy;if(s->allowed)return 1;
    /* Availability overrides a concurrency target, preserving completion. */
    for(int i=0;i<bitmap->valid_length;i++)if(p->copies[i]==1&&get_bit_value(bitmap,i)==0&&
        get_bit_value(&s->peer->bitmap,i)==1)return 1;
    return 0;
}
int smart_request(Peer *peer) {
    SmartPolicy *p=smart_policy;Source *s=source_of(peer);
    if(!p||!s||peer->state!=DATA||peer->peer_choking||!peer->am_interested)return -1;
    int admitted=source_eligible(s),has_work=0;
    for(int i=0;i<JOBS;i++)has_work|=s->jobs[i].piece>=0;
    if(!admitted&&!has_work)return -1;
    int peers=0;
    for(int i=0;i<p->count;i++)peers+=p->sources[i].peer->state==DATA&&!p->sources[i].peer->peer_choking;
    if(peers>p->peer_target)peers=p->peer_target;
    if(peers<1)peers=1;
    int window=(p->slice_target+peers-1)/peers;if(window>128)window=128;if(window<1)window=1;
    int per_peer=(p->block_target+peers-1)/peers+1;if(per_peer>JOBS)per_peer=JOBS;
    if(per_peer>smart_config.max_peer_jobs)per_peer=smart_config.max_peer_jobs;
    int blocks=active_blocks(),pending=pending_slices();
    while(s->pending<window&&pending<p->slice_target) {
        PieceJob *job=NULL;int jobs=0;
        for(int n=0;n<JOBS;n++) {
            int i=p->slice_mode==1?(s->cursor+n)%JOBS:n;PieceJob *q=&s->jobs[i];
            if(q->piece<0)continue;
            jobs++;
            long long left=file_length-(long long)q->piece*piece_length;
            int bytes=left<piece_length?(int)left:piece_length;
            if(!job&&q->next*SLICE<bytes){job=q;if(p->slice_mode==1)s->cursor=(i+1)%JOBS;}
        }
        if(!job) {
            if(!admitted)break;
            if(jobs>=per_peer||blocks>=p->block_target||((long long)blocks+1)*piece_length>12*1024*1024)break;
            int piece=pick_piece(s);if(piece<0)break;
            for(int i=0;i<JOBS;i++)if(s->jobs[i].piece<0){job=&s->jobs[i];break;}
            if(!job)break;
            job->received=calloc((size_t)p->slices,1);job->sent_at=calloc((size_t)p->slices,sizeof(double));
            if(!job->received||!job->sent_at){free(job->received);free(job->sent_at);job->received=NULL;job->sent_at=NULL;return -1;}
            job->piece=piece;job->next=job->pending=0;p->owner[piece]=(int)(s-p->sources);blocks++;
            printf("SMART_PICK %.6f %u %d %d %d\n",smart_clock()-p->start,peer->port,piece,p->priority[piece],holders(piece));
        }
        int piece=job->piece,begin=job->next*SLICE;
        long long left=file_length-(long long)piece*piece_length;int bytes=left<piece_length?(int)left:piece_length;
        int length=bytes-begin;if(length>SLICE)length=SLICE;
        Request_piece *request=malloc(sizeof(*request));if(!request)return -1;
        if(create_request_msg(piece,begin,length,peer)){free(request);break;}
        Request_piece **tail=&peer->Request_piece_head;while(*tail)tail=&(*tail)->next;
        *request=(Request_piece){piece,begin,length,NULL};*tail=request;
        job->sent_at[job->next]=smart_clock();job->next++;job->pending++;s->pending++;pending++;
    }
    return 0;
}
int smart_stalled(Peer *peer,double now) {
    Source *s=source_of(peer);if(!s)return 0;
    if(peer->peer_choking){s->last_payload=now;return 0;}
    return s->pending>0&&now-s->last_payload>fmax(smart_config.stall_seconds,4*s->rtt);
}

static int learn(SmartPolicy *p,Learner *a,double reward,double now,double epoch,int enabled) {
    if(now<a->next)return a->values[a->current];
    int current=a->current;
    a->value[current]=a->samples[current] ? .65*a->value[current]+.35*reward:reward;
    a->samples[current]++;
    int next=-1;
    for(int i=0;i<a->count;i++)if(!a->samples[i]){next=i;break;}
    if(next<0) {
        double maximum=0;
        for(int i=0;i<a->count;i++)if(a->value[i]>maximum)maximum=a->value[i];
        for(int i=0;i<a->count;i++)if(a->value[i]>=maximum){next=i;break;}
        if(enabled && random_next(p)%10==0)next=(int)(random_next(p)%(unsigned)a->count);
    }
    if(next<0)next=0;
    a->current=next;a->next=now+epoch;return a->values[next];
}
int smart_regular_slots(void){return smart_policy?smart_policy->slots:smart_config.regular;}
int smart_initial_workers(void){return smart_policy?smart_policy->workers:1;}
static void choke_tick(SmartPolicy *p,double now,int complete) {
    if(now-p->last_choke<smart_config.choke_epoch)return;
    double elapsed=now-p->last_choke;if(elapsed<=0)elapsed=1;
    int interested=0;double up=0;
    for(int i=0;i<p->count;i++) {
        Source *s=&p->sources[i];s->regular=s->probe=0;up+=s->transmitted;
        interested+=s->peer->state==DATA && s->peer->peer_interested;
    }
    if(!smart_config.speed_adaptive && smart_config.auto_regular && interested) {
        /* Use the upload result for upload grants; pure seed downloads cannot train this. */
        double reward=fmax(0,up-p->previous_up)/elapsed;
        p->slots=learn(p,&p->regular,reward,now,smart_config.choke_epoch,smart_config.exploration);
    } else if(!smart_config.auto_regular) p->slots=smart_config.regular;
    p->previous_up=up;p->last_choke=now;
    for(int k=0;k<p->slots;k++) {
        Source *best=NULL;
        for(int i=0;i<p->count;i++) {
            Source *s=&p->sources[i];Peer *q=s->peer;
            if(q->state!=DATA||!q->peer_interested||s->regular)continue;
            double score=complete?s->upload_rate:s->rate;
            double previous=best?(complete?best->upload_rate:best->rate):-1;
            if(!best||score>previous)best=s;
        }
        if(!best)break;
        best->regular=1;
    }
    for(int k=0;k<smart_config.optimistic;k++) {
        Source *probe=NULL;
        for(int i=0;i<p->count;i++) {
            Source *s=&p->sources[i];Peer *q=s->peer;
            if(q->state!=DATA||!q->peer_interested||s->regular||s->probe)continue;
            if(!probe||s->last_probe<probe->last_probe)probe=s;
        }
        if(probe){probe->probe=1;probe->last_probe=now;}
    }
    /* Revoke before granting; retain failed revocations in the budget. */
    int granted=0;
    for(int i=0;i<p->count;i++) {
        Source *s=&p->sources[i];Peer *q=s->peer;
        if(q->state!=DATA||q->am_choking)continue;
        if(!s->regular&&!s->probe && create_chock_interested_msg(0,q)==0){q->am_choking=1;cancel_requested_list(q);}
        granted+=!q->am_choking;
    }
    for(int i=0;i<p->count;i++) {
        Source *s=&p->sources[i];Peer *q=s->peer;
        if(q->state==DATA && q->am_choking && (s->regular||s->probe) &&
           granted<p->slots+smart_config.optimistic && create_chock_interested_msg(1,q)==0){q->am_choking=0;granted++;}
    }
    printf("SMART_GRANTS %.6f %d %d %d %d\n",now-p->start,p->slots,smart_config.optimistic,granted,interested);
}

typedef struct {int peers,threads,blocks,slices,regular,piece,slice;} SpeedArm;
static const SpeedArm arms[6]={
    {4,2,8,32,4,0,0},{8,4,16,128,6,1,0},{12,8,32,256,8,3,2},
    {16,12,48,512,12,3,1},{24,16,48,512,16,3,0},{12,4,32,256,12,3,0}};
static void apply_arm(SmartPolicy *p,int arm) {
    const SpeedArm *a=&arms[arm];p->peer_target=a->peers;p->block_target=a->blocks;
    p->slice_target=a->slices;p->piece_mode=a->piece;p->slice_mode=a->slice;
    if(smart_config.auto_threads)p->workers=a->threads;
    if(smart_config.auto_regular)p->slots=a->regular;
}
static void speed_control(SmartPolicy *p,double now) {
    if(!smart_config.speed_adaptive||now<p->arm_next)return;
    int old=p->arm;double span=now-p->arm_time;
    double reward=fmax(0,p->verified_bytes-p->arm_verified)/span;
    p->arm_value[old]=p->arm_samples[old]?.6*p->arm_value[old]+.4*reward:reward;
    p->arm_samples[old]++;p->decisions++;
    /* Speed priority: test the four high-throughput candidates. Low-concurrency
     * configurations remain independent sensitivity controls, not obligatory
     * cold-start exploration paid for by every short download. */
    int order[4]={4,3,2,5},next=-1;
    for(int k=0;k<4;k++)if(!p->arm_samples[order[k]]){next=order[k];break;}
    const char *reason="calibrate";
    if(next<0) {
        next=4;double best=-1,scale=1;
        for(int n=0;n<4;n++){int k=order[n];if(p->arm_value[k]>scale)scale=p->arm_value[k];}
        for(int n=0;n<4;n++){int k=order[n];
            double ucb=p->arm_value[k]+.08*scale*sqrt(log((double)p->decisions+1)/p->arm_samples[k]);
            if(ucb>best){best=ucb;next=k;}}
        reason="discounted_ucb";
    }
    p->arm=next;apply_arm(p,next);p->arm_verified=p->verified_bytes;p->arm_time=now;
    p->arm_next=now+smart_config.thread_epoch;
    printf("SPEED_DECISION {\"seconds\":%.6f,\"old_arm\":%d,\"new_arm\":%d,\"verified_mib_s\":%.6f,\"reason\":\"%s\"}\n",
           now-p->start,old,next,reward/1048576,reason);
}
int smart_tick(double now,int workers) {
    SmartPolicy *p=smart_policy;if(!p)return workers;
    double elapsed=now-p->last;if(elapsed<.1)return p->workers;
    double down=0,up=0;int active=0,interested=0,granted=0;
    memset(p->copies,0,(size_t)bitmap->valid_length*sizeof(int));
    for(int i=0;i<p->count;i++) {
        Source *s=&p->sources[i];Peer *q=s->peer;
        s->rate=.65*s->rate+.35*(q->down_total-s->down)/elapsed;
        s->upload_rate=.65*s->upload_rate+.35*(s->transmitted-s->up)/elapsed;
        s->down=q->down_total;s->up=s->transmitted;down+=q->down_total;up+=s->transmitted;
        active+=s->pending>0;interested+=q->state==DATA&&q->peer_interested;
        granted+=q->state==DATA&&!q->am_choking;s->allowed=0;
        if(q->state==DATA)for(int j=0;j<bitmap->valid_length;j++)p->copies[j]+=get_bit_value(&q->bitmap,j)==1;
    }
    speed_control(p,now);
    if(p->peer_target>p->count)p->peer_target=p->count;
    int budget=p->peer_target;
    for(int k=0;k<budget;k++){
        Source *best=NULL;
        for(int i=0;i<p->count;i++){Source *s=&p->sources[i];
            if(s->allowed||s->peer->state!=DATA||s->peer->peer_choking)continue;
            if(!best||s->rate>best->rate)best=s;}
        if(!best)break;
        best->allowed=1;
    }
    /* A cold-source probe consumes an existing slot rather than adding a second budget. */
    if(budget>1&&p->count>budget){Source *probe=NULL,*worst=NULL;
        for(int i=0;i<p->count;i++){Source *s=&p->sources[i];if(s->peer->state!=DATA||s->peer->peer_choking)continue;
            if(!s->allowed&&(!probe||s->last_probe<probe->last_probe))probe=s;
            if(s->allowed&&(!worst||s->rate<worst->rate))worst=s;}
        if(probe&&worst&&now-probe->last_probe>=smart_config.thread_epoch){worst->allowed=0;probe->allowed=1;probe->last_probe=now;}}
    choke_tick(p,now,download_piece_num==bitmap->valid_length);
    granted=0;
    for(int i=0;i<p->count;i++)granted+=p->sources[i].peer->state==DATA&&!p->sources[i].peer->am_choking;
    double rate=fmax(0,down-p->previous_down)/elapsed;
    double verified=fmax(0,p->verified_bytes-p->previous_verified)/elapsed;
    int piece_mode=p->piece_mode;
    if(piece_mode==3){int lo=CAP+1,hi=0;for(int i=0;i<bitmap->valid_length;i++)if(get_bit_value(bitmap,i)==0&&p->copies[i]){
        if(p->copies[i]<lo)lo=p->copies[i];
        if(p->copies[i]>hi)hi=p->copies[i];}
        piece_mode=(lo==1||lo*2<hi)?1:2;}
    const char *piece_names[]={"sequential","rarest","shortest","auto"};
    printf("SPEED_STATE {\"seconds\":%.6f,\"arm\":%d,\"peers_target\":%d,\"peers_active\":%d,\"threads_target\":%d,\"threads_actual\":%d,\"blocks_target\":%d,\"blocks_active\":%d,\"slices_target\":%d,\"slices_pending\":%d,\"regular_before\":%d,\"regular_optimized\":%d,\"granted\":%d,\"interested\":%d,\"optimistic\":%d,\"piece_strategy\":\"%s\",\"slice_strategy\":\"%s\",\"received_mib_s\":%.6f,\"verified_mib_s\":%.6f,\"verified_pieces\":%d}\n",
        now-p->start,p->arm,p->peer_target,active,p->workers,workers,p->block_target,active_blocks(),
        p->slice_target,pending_slices(),p->baseline_slots,p->slots,granted,interested,smart_config.optimistic,
        piece_names[piece_mode],p->slice_mode==1?"interleave":"contiguous",rate/1048576,verified/1048576,download_piece_num);
    printf("SMART_STATE %.6f %d %d %d %.0f %.0f %d\n",now-p->start,workers,p->slots,smart_config.optimistic,rate,up,download_piece_num);
    p->previous_down=down;p->previous_verified=p->verified_bytes;p->last=now;
    return p->workers;
}
