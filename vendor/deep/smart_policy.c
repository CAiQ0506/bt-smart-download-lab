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
    .thread_epoch=1.0, .choke_epoch=10.0, .seed_seconds=0, .stall_seconds=6, .seed=17 };
typedef struct {
    Peer *peer;
    int piece, next, pending, rejected;
    unsigned char *received;
    double *sent_at;
    unsigned int down, up;
    unsigned int transmitted;
    double rate, upload_rate, rtt, last_payload, last_probe;
    int regular, probe;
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
        for(int i=0;i<a->count;i++)if(a->value[i]>=maximum*.98){a->current=i;break;}
        *destination[n]=*a;
    }
    if(threads.count&&smart_config.auto_threads)p->workers=p->threads.values[p->threads.current];
    if(regular.count&&smart_config.auto_regular)p->slots=p->regular.values[p->regular.current];
    return 0;
}
int smart_init(void) {
    SmartPolicy *p=calloc(1,sizeof(*p)); if(!p)return -1;
    smart_policy=p; p->slices=(piece_length+SLICE-1)/SLICE;
    p->owner=malloc((size_t)bitmap->valid_length*sizeof(int));
    p->priority=malloc((size_t)bitmap->valid_length*sizeof(int));
    p->done=calloc((size_t)bitmap->valid_length,1);
    if(!p->owner||!p->priority||!p->done){smart_free();return -1;}
    for(int i=0;i<bitmap->valid_length;i++)p->owner[i]=-1;
    p->start=p->last=smart_clock(); p->last_choke=p->start-smart_config.choke_epoch;
    p->rng=smart_config.seed?smart_config.seed:1;
    p->threads=(Learner){.values={1,2,4,8,12,16},.count=6,.current=0,.next=p->start+smart_config.thread_epoch};
    p->regular=(Learner){.values={1,2,4,6,8},.count=5,.current=2,.next=p->start+smart_config.choke_epoch};
    p->slots=smart_config.regular;p->workers=smart_config.auto_threads?1:smart_config.threads;
    p->last_complete=download_piece_num;
    if(load_priorities(p)||load_neural_priors(p)){smart_free();return -1;}
    return 0;
}
void smart_free(void) {
    SmartPolicy *p=smart_policy;if(!p)return;
    for(int i=0;i<p->count;i++){free(p->sources[i].received);free(p->sources[i].sent_at);}
    free(p->owner);free(p->priority);free(p->done);free(p->file_first);free(p->file_last);free(p);smart_policy=NULL;
}
void smart_register(Peer *peer) {
    SmartPolicy *p=smart_policy;
    if(!p || source_of(peer) || p->count==CAP)return;
    Source *s=&p->sources[p->count++];s->peer=peer;s->piece=-1;
    s->received=calloc((size_t)p->slices,1);s->sent_at=calloc((size_t)p->slices,sizeof(double));
    if(!s->received||!s->sent_at){fprintf(stderr,"Cannot allocate slice scheduler\n");exit(1);}
    s->last_payload=p->start;
}
static void release_piece(Source *s) {
    SmartPolicy *p=smart_policy;
    if(s->piece>=0)p->owner[s->piece]=-1;
    s->piece=-1;s->next=s->pending=0;
    memset(s->received,0,(size_t)p->slices);memset(s->sent_at,0,(size_t)p->slices*sizeof(double));
}
void smart_disconnect(Peer *peer) {
    Source *s=source_of(peer);if(!s)return;
    release_piece(s);s->regular=s->probe=0;
}
void smart_received(Peer *peer,int piece,int begin,int length) {
    Source *s=source_of(peer);if(!s)return;
    double now=smart_clock();s->last_payload=now;
    if(s->piece==piece && begin>=0 && begin/SLICE<smart_policy->slices) {
        int index=begin/SLICE;
        if(!s->received[index]) {
            s->received[index]=1;if(s->pending)s->pending--;
            double elapsed=now-s->sent_at[index];
            if(elapsed>0)s->rtt=s->rtt?.75*s->rtt+.25*elapsed:elapsed;
        }
    }
    (void)length;
}
void smart_sent(Peer *peer,unsigned int payload_bytes) {
    Source *s=source_of(peer);if(s)s->transmitted+=payload_bytes;
}
void smart_verified(int piece) {
    SmartPolicy *p=smart_policy;if(!p||piece<0||piece>=bitmap->valid_length)return;
    if(!p->done[piece]) {
        long long left=file_length-(long long)piece*piece_length;
        p->verified_bytes+=left<piece_length?left:piece_length;p->done[piece]=1;
        printf("SMART_COMMIT %.6f %d %d\n",smart_clock()-p->start,piece,p->priority[piece]);
    }
    if(p->owner[piece]>=0)release_piece(&p->sources[p->owner[piece]]);
}
void smart_rejected(int piece) {
    SmartPolicy *p=smart_policy;if(!p||piece<0||piece>=bitmap->valid_length)return;
    if(p->owner[piece]>=0){Source *s=&p->sources[p->owner[piece]];s->rejected++;release_piece(s);}
}
static int holders(int piece) {
    int n=0;SmartPolicy *p=smart_policy;
    for(int i=0;i<p->count;i++){
        Peer *q=p->sources[i].peer;
        if(q->state==DATA && get_bit_value(&q->bitmap,piece)==1)n++;
    }
    return n;
}
static int file_remaining_cost(int piece) {
    SmartPolicy *p=smart_policy;int cost=100000000;
    if(!smart_config.priorities)return cost;
    for(int f=0;f<p->file_count;f++) {
        if(piece<p->file_first[f]||piece>p->file_last[f])continue;
        int missing=0;
        for(int i=p->file_first[f];i<=p->file_last[f];i++)missing+=get_bit_value(bitmap,i)==0;
        if(missing<cost)cost=missing;
    }
    return cost;
}
static int pick_piece(Source *s) {
    SmartPolicy *p=smart_policy;int best=-1,best_priority=-1,rarest=100000,seen=0,random_pick=-1,best_cost=100000000;
    for(int i=0;i<bitmap->valid_length;i++) {
        if(p->owner[i]>=0||get_bit_value(bitmap,i)!=0||get_bit_value(&s->peer->bitmap,i)!=1)continue;
        if(smart_config.mode==SMART_FIFO)return i;
        int copies=holders(i),priority=smart_config.mode==SMART_ADAPTIVE?p->priority[i]:1;
        int cost=smart_config.mode==SMART_ADAPTIVE?file_remaining_cost(i):100000000;
        if(best<0 || priority>best_priority || (priority==best_priority &&
           (copies<rarest || (copies==rarest && cost<best_cost)))) {
            best=i;best_priority=priority;rarest=copies;best_cost=cost;
        }
        if(random_next(p)%++seen==0)random_pick=i;
    }
    if(smart_config.mode==SMART_PREVIOUS && smart_config.exploration && random_next(p)%10==0)return random_pick;
    return best;
}
static int source_eligible(Source *s,double now) {
    SmartPolicy *p=smart_policy;
    if(smart_config.mode!=SMART_ADAPTIVE || s->piece>=0 || p->count<=4)return 1;
    /* Rank only observed sources. Cold sources get a rotating probe opportunity. */
    int better=0;
    for(int i=0;i<p->count;i++)if(p->sources[i].rate>s->rate*1.05+1)better++;
    if(better<8)return 1;
    double oldest=now;Source *probe=NULL;
    for(int i=0;i<p->count;i++) {
        Source *q=&p->sources[i];
        if(q->peer->state==DATA && q->piece<0 && q->last_probe<=oldest){oldest=q->last_probe;probe=q;}
    }
    if(smart_config.exploration && probe==s && now-s->last_probe>=smart_config.thread_epoch) {
        s->last_probe=now;return 1;
    }
    /* Do not starve a piece whose only currently known holder is this source. */
    for(int i=0;i<bitmap->valid_length;i++)
        if(get_bit_value(bitmap,i)==0 && get_bit_value(&s->peer->bitmap,i)==1 && holders(i)==1)return 1;
    return 0;
}
int smart_request(Peer *peer) {
    SmartPolicy *p=smart_policy;Source *s=source_of(peer);
    if(!p||!s||peer->state!=DATA||peer->peer_choking||!peer->am_interested)return -1;
    if(s->piece>=0 && (get_bit_value(bitmap,s->piece)==1 || !peer->Request_piece_head))release_piece(s);
    if(s->piece<0) {
        if(!source_eligible(s,smart_clock()))return -1;
        int active=0;for(int i=0;i<p->count;i++)active+=p->sources[i].piece>=0;
        if((long long)(active+1)*piece_length>12*1024*1024)return -1;
        int piece=pick_piece(s);if(piece<0)return -1;
        s->piece=piece;p->owner[piece]=(int)(s-p->sources);s->last_payload=smart_clock();
        printf("SMART_PICK %.6f %u %d %d %d\n",smart_clock()-p->start,peer->port,piece,p->priority[piece],holders(piece));
    }
    int piece=s->piece;
    long long left=file_length-(long long)piece*piece_length;
    int bytes=left<piece_length?(int)left:piece_length;
    int window=4;
    if(smart_config.mode==SMART_ADAPTIVE) {
        /* BDP window: observed byte rate times observed response latency. */
        double predicted=s->rate*s->rtt/SLICE;
        window=4+(int)ceil(predicted);if(window>16)window=16;
    }
    Request_piece **tail=&peer->Request_piece_head;while(*tail)tail=&(*tail)->next;
    while(s->pending<window && s->next*SLICE<bytes) {
        int slice=s->next,begin=slice*SLICE,length=bytes-begin;if(length>SLICE)length=SLICE;
        Request_piece *r=malloc(sizeof(*r));if(!r)return -1;
        if(create_request_msg(piece,begin,length,peer)){free(r);return -1;}
        *r=(Request_piece){piece,begin,length,NULL};*tail=r;tail=&r->next;
        s->sent_at[slice]=smart_clock();s->pending++;s->next++;
    }
    return 0;
}
int smart_stalled(Peer *peer,double now) {
    Source *s=source_of(peer);if(!s||smart_config.mode!=SMART_ADAPTIVE)return 0;
    double timeout=fmax(smart_config.stall_seconds,4*s->rtt);
    return s->pending>0 && now-s->last_payload>timeout;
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
        for(int i=0;i<a->count;i++)if(a->value[i]>=maximum*.95){next=i;break;}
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
    if(smart_config.auto_regular && interested) {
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
int smart_tick(double now,int workers) {
    SmartPolicy *p=smart_policy;if(!p)return workers;
    double elapsed=now-p->last;
    if(elapsed<.1)return p->workers;
    double total_down=0,total_up=0;
    for(int i=0;i<p->count;i++) {
        Source *s=&p->sources[i];Peer *q=s->peer;
        double rate=(q->down_total-s->down)/elapsed,upload=(s->transmitted-s->up)/elapsed;
        double alpha=smart_config.mode==SMART_FIFO?1.0:.35;
        s->rate=(1-alpha)*s->rate+alpha*rate;s->upload_rate=(1-alpha)*s->upload_rate+alpha*upload;
        s->down=q->down_total;s->up=s->transmitted;total_down+=q->down_total;total_up+=s->transmitted;
    }
    double rate=(total_down-p->previous_down)/elapsed;
    if(smart_config.auto_threads && now>=p->threads.next) {
        /* Window reward is independently accumulated since the last thread decision. */
        double span=now-(p->threads.next-smart_config.thread_epoch);
        double useful=p->verified_bytes-p->previous_verified;
        if(useful==0)useful=fmax(0,total_down-p->previous_down);
        p->workers=learn(p,&p->threads,useful/span,now,smart_config.thread_epoch,smart_config.exploration);
        p->previous_verified=p->verified_bytes;
    }
    choke_tick(p,now,download_piece_num==bitmap->valid_length);
    printf("SMART_STATE %.6f %d %d %d %.0f %.0f %d\n",now-p->start,workers,p->slots,
           smart_config.optimistic,rate,total_up,download_piece_num);
    p->previous_down=total_down;p->last=now;
    return p->workers;
}
