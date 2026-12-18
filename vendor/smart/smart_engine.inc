/* One worker leases one Peer for an I/O turn. Connection and thread counts
 * are independent; each Peer has at most one concurrent socket owner. */
#include "smart_policy.h"
typedef struct { DownloadPool base; int phase[MAX_ENDPOINTS], busy[MAX_ENDPOINTS]; unsigned int cursor; double tokens, token_time; } SmartEngine;
typedef struct { SmartEngine *engine; unsigned int id; atomic_int retire; } SmartWorker;
static unsigned int smart_payload_sent(Peer *peer,int begin,int bytes) {
    const unsigned char *data=(unsigned char *)peer->out_msg_copy;
    int total=peer->msg_copy_index+peer->msg_copy_len,offset=0,end=begin+bytes;
    unsigned int payload=0;
    if(total>=20 && data[0]==19 && !memcmp(data+1,"BitTorrent protocol",19))offset=68;
    while(offset+4<=total) {
        unsigned int size=((unsigned)data[offset]<<24)|((unsigned)data[offset+1]<<16)|
                          ((unsigned)data[offset+2]<<8)|data[offset+3];
        if(size>(unsigned)(total-offset-4))break;
        if(size>=9 && data[offset+4]==7) {
            int left=begin>offset+13?begin:offset+13;
            int right=end<offset+4+(int)size?end:offset+4+(int)size;
            if(right>left)payload+=(unsigned)(right-left);
        }
        offset+=4+(int)size;
    }
    return payload;
}
static void smart_close_connection(SmartEngine *engine,unsigned int index,int parser_closed) {
    Peer *peer=engine->base.peers[index];
    if(!parser_closed && peer->socket>=0)close(peer->socket);
    clear_btcache_before_peer_close(peer);cancel_request_list(peer);cancel_requested_list(peer);
    smart_disconnect(peer);peer->state=CLOSING;peer->socket=-1;engine->phase[index]=3;
}
static void *smart_io_worker(void *argument) {
    SmartWorker *worker=argument;SmartEngine *engine=worker->engine;DownloadPool *pool=&engine->base;
    printf("SMART_WORKER_START %u %lu\n",worker->id,(unsigned long)pthread_self());
    while(!stopping(pool) && !atomic_load(&worker->retire)) {
        pthread_mutex_lock(&pool->core);
        int selected=-1,connecting=0,fallback=-1;
        for(unsigned int step=0;step<pool->count;step++) {
            unsigned int i=(engine->cursor+step)%pool->count;
            if(engine->busy[i] || engine->phase[i]==3)continue;
            if(engine->phase[i]==0){selected=(int)i;connecting=1;engine->phase[i]=1;break;}
            if(engine->phase[i]!=2)continue;
            Peer *q=pool->peers[i];
            if(q->state==CLOSING){smart_close_connection(engine,i,1);continue;}
            if(smart_stalled(q,now_seconds())){printf("SMART_TIMEOUT %u\n",q->port);smart_close_connection(engine,i,0);continue;}
            prepare_send_have_msg();
            if(q->state==DATA && !q->peer_choking)smart_request(q);
            if(!q->msg_copy_len) {
                create_response_message(q);
                if(q->state==CLOSING){smart_close_connection(engine,i,1);continue;}
                memcpy(q->out_msg_copy,q->out_msg,(size_t)q->msg_len);
                q->msg_copy_len=q->msg_len;q->msg_copy_index=0;q->msg_len=0;
            }
            if(fallback<0)fallback=(int)i;
            struct pollfd probe={q->socket,POLLIN|(q->msg_copy_len?POLLOUT:0),0};
            if(poll(&probe,1,0)>0){selected=(int)i;break;}
        }
        if(selected<0)selected=fallback;
        if(selected<0){pthread_mutex_unlock(&pool->core);struct timespec pause={0,2000000};nanosleep(&pause,NULL);continue;}
        unsigned int index=(unsigned int)selected;engine->busy[index]=1;engine->cursor=(index+1)%pool->count;
        Peer *peer=pool->peers[index];
        int fd=peer->socket,outgoing=connecting?0:peer->msg_copy_len,room=MSG_SIZE-peer->buff_len;
        if(smart_config.upload_limit && outgoing) {
            double instant=now_seconds();
            engine->tokens=fmin(smart_config.upload_limit*.1,engine->tokens+(instant-engine->token_time)*smart_config.upload_limit);
            engine->token_time=instant;
            if(outgoing>(int)engine->tokens)outgoing=(int)engine->tokens;
            engine->tokens-=outgoing;
        }
        unsigned char send_buffer[MSG_SIZE],receive_buffer[MSG_SIZE];
        if(outgoing)memcpy(send_buffer,peer->out_msg_copy+peer->msg_copy_index,(size_t)outgoing);
        pthread_mutex_unlock(&pool->core);
        if(connecting) {
            fd=connect_host(peer->ip,peer->port,pool);
            pthread_mutex_lock(&pool->core);
            if(fd<0){engine->phase[index]=3;peer->state=CLOSING;}
            else{int socket_buffer=32768;setsockopt(fd,SOL_SOCKET,SO_SNDBUF,&socket_buffer,sizeof(socket_buffer));
                peer->socket=fd;peer->state=INITIAL;engine->phase[index]=2;
                peer->start_timestamp=peer->recet_timestamp=time(NULL);printf("SMART_CONNECT %u %u\n",worker->id,peer->port);}
            engine->busy[index]=0;pthread_mutex_unlock(&pool->core);continue;
        }
        struct pollfd descriptor={fd,POLLIN|(outgoing?POLLOUT:0),0};
        int ready=poll(&descriptor,1,10),failed=ready<0 && errno!=EINTR;
        ssize_t sent=0,got=0;
        if(ready>0 && (descriptor.revents&POLLOUT)) {
            sent=send(fd,send_buffer,(size_t)outgoing,0);
            if(sent<0 && errno!=EAGAIN && errno!=EWOULDBLOCK && errno!=EINTR)failed=1;
        }
        if(ready>0 && (descriptor.revents&POLLIN)) {
            got=room>0?recv(fd,receive_buffer,(size_t)room,0):0;
            if(got==0)failed=1;
            if(got<0 && errno!=EAGAIN && errno!=EWOULDBLOCK && errno!=EINTR)failed=1;
        }
        if(ready>0 && (descriptor.revents&(POLLERR|POLLHUP|POLLNVAL)) && got<=0)failed=1;
        pthread_mutex_lock(&pool->core);
        if(smart_config.upload_limit && outgoing)engine->tokens+=outgoing-(sent>0?sent:0);
        if(sent>0){smart_sent(peer,smart_payload_sent(peer,peer->msg_copy_index,(int)sent));
            peer->msg_copy_index+=(int)sent;peer->msg_copy_len-=(int)sent;peer->recet_timestamp=time(NULL);}
        if(got>0) {
            memcpy(peer->in_buff+peer->buff_len,receive_buffer,(size_t)got);peer->buff_len+=(int)got;
            int complete_bytes=0;
            int complete=is_complete_message((unsigned char *)peer->in_buff,peer->buff_len,&complete_bytes);
            if(complete==1)parse_response(peer);else if(complete_bytes>0)parse_response_uncomplete_msg(peer,complete_bytes);
            if(peer->peer_choking && !peer->Request_piece_head)smart_disconnect(peer);
            if(download_piece_num!=pool->checkpoint) {
                if(checkpoint_bitmap()){fprintf(stderr,"Cannot persist intelligent checkpoint\n");atomic_store(&pool->stop,1);}
                pool->checkpoint=download_piece_num;
            }
        }
        if(failed || peer->state==CLOSING)smart_close_connection(engine,index,peer->state==CLOSING);
        engine->busy[index]=0;pthread_mutex_unlock(&pool->core);
    }
    printf("SMART_WORKER_STOP %u\n",worker->id);return NULL;
}
int download_intelligent(void) {
    atomic_store(&interrupted,0);
    struct sigaction action={0};action.sa_handler=request_stop;sigemptyset(&action.sa_mask);
    sigaction(SIGINT,&action,NULL);sigaction(SIGTERM,&action,NULL);signal(SIGPIPE,SIG_IGN);
    SmartEngine engine={.base={.core=PTHREAD_MUTEX_INITIALIZER}};DownloadPool *pool=&engine.base;
    atomic_init(&pool->stop,0);threaded_download=1;engine.token_time=now_seconds();
    if(recheck_saved_pieces()){fprintf(stderr,"Cannot validate checkpoint\n");return 1;}
    pool->checkpoint=download_piece_num;
    if(smart_init())return 1;
    if(discover_peers(pool)){smart_free();return 1;}
    for(unsigned int i=0;i<pool->count;i++)smart_register(pool->peers[i]);
    pthread_t handles[16];SmartWorker workers[16];int running[16]={0};
    for(int i=0;i<16;i++){workers[i].engine=&engine;workers[i].id=(unsigned)i;atomic_init(&workers[i].retire,0);}
    int target=smart_config.auto_threads?1:smart_config.threads,active=0,previous=download_piece_num;
    double last_progress=now_seconds(),seed_deadline=0;
    while(!stopping(pool)) {
        for(int i=0;i<16;i++) {
            if(i<target && !running[i]) {
                atomic_store(&workers[i].retire,0);
                if(!pthread_create(&handles[i],NULL,smart_io_worker,&workers[i])){running[i]=1;active++;}
            }
            if(i>=target && running[i]){atomic_store(&workers[i].retire,1);pthread_join(handles[i],NULL);running[i]=0;active--;}
        }
        pthread_mutex_lock(&pool->core);
        double now=now_seconds();int complete=download_piece_num==pieces_length/20;
        if(download_piece_num!=previous){previous=download_piece_num;last_progress=now;}
        target=smart_tick(now,active);
        int live=0;for(unsigned int i=0;i<pool->count;i++)live+=engine.phase[i]!=3;
        if(complete && !seed_deadline)seed_deadline=now+smart_config.seed_seconds;
        int finished=(complete && now>=seed_deadline) || (!complete && (!live || now-last_progress>180));
        pthread_mutex_unlock(&pool->core);
        if(finished || !active)break;
        struct timespec pause={0,50000000};nanosleep(&pause,NULL);
    }
    atomic_store(&pool->stop,1);
    for(int i=0;i<16;i++)if(running[i])pthread_join(handles[i],NULL);
    int complete=download_piece_num==pieces_length/20,persisted=checkpoint_bitmap();
    for(unsigned int i=0;i<pool->count;i++)if(engine.phase[i]==2)smart_close_connection(&engine,i,0);
    smart_free();pthread_mutex_destroy(&pool->core);
    if(complete&&!persisted)puts("++++++ All Files Downloaded Successfully +++++");
    else fprintf(stderr,"Incomplete intelligent download: %d/%d pieces\n",download_piece_num,pieces_length/20);
    return interrupted?130:complete&&!persisted?0:1;
}
