#include <errno.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bitfield.h"
#include "data.h"
#include "parallel.h"
#include "parse_metafile.h"
#include "smart_policy.h"
int download_intelligent(void);
static double number(const char *text,double minimum,double maximum) {
    char *end;errno=0;double value=strtod(text,&end);
    if(errno||end==text||*end||!isfinite(value)||value<minimum||value>maximum){fprintf(stderr,"Invalid option: %s\n",text);exit(2);}
    return value;
}
static unsigned int integer(const char *text,unsigned int minimum,unsigned int maximum) {
    double value=number(text,minimum,maximum);
    if(value!=floor(value)){fprintf(stderr,"Expected integer: %s\n",text);exit(2);}
    return (unsigned int)value;
}
int main(int argc,char **argv) {
    const char *torrent=NULL;
    for(int i=1;i<argc;i++) {
        if(!strcmp(argv[i],"--no-priority")){smart_config.priorities=0;continue;}
        if(!strcmp(argv[i],"--no-exploration")){smart_config.exploration=0;continue;}
        if(!strcmp(argv[i],"--checkpoint-all")){smart_config.checkpoint_all=1;continue;}
        if(argv[i][0]!='-'){if(torrent){fprintf(stderr,"One torrent per run\n");return 2;}torrent=argv[i];continue;}
        if(i+1>=argc){fprintf(stderr,"Missing option value\n");return 2;}
        const char *key=argv[i],*value=argv[++i];
        if(!strcmp(key,"--threads")) {
            smart_config.auto_threads=!strcmp(value,"auto");
            if(!smart_config.auto_threads)smart_config.threads=(int)integer(value,1,16);
        } else if(!strcmp(key,"--regular")) {
            smart_config.auto_regular=!strcmp(value,"auto");
            if(!smart_config.auto_regular)smart_config.regular=(int)integer(value,0,32);
        } else if(!strcmp(key,"--optimistic"))smart_config.optimistic=(int)integer(value,0,4);
        else if(!strcmp(key,"--thread-epoch"))smart_config.thread_epoch=number(value,.25,120);
        else if(!strcmp(key,"--choke-epoch"))smart_config.choke_epoch=number(value,.25,120);
        else if(!strcmp(key,"--seed-seconds"))smart_config.seed_seconds=number(value,0,3600);
        else if(!strcmp(key,"--stall-seconds"))smart_config.stall_seconds=number(value,.5,180);
        else if(!strcmp(key,"--seed"))smart_config.seed=integer(value,1,4294967295U);
        else if(!strcmp(key,"--priority-file"))smart_config.priority_path=value;
        else if(!strcmp(key,"--neural-priors"))smart_config.neural_prior_path=value;
        else if(!strcmp(key,"--upload-limit"))smart_config.upload_limit=integer(value,16384,524288000);
        else if(!strcmp(key,"--tuning")) {
            if(strcmp(value,"on")&&strcmp(value,"off")){fprintf(stderr,"tuning: on|off\n");return 2;}
            smart_config.speed_adaptive=!strcmp(value,"on");
        } else if(!strcmp(key,"--download-peers"))smart_config.download_peers=(int)integer(value,1,64);
        else if(!strcmp(key,"--blocks"))smart_config.active_blocks=(int)integer(value,1,48);
        else if(!strcmp(key,"--slices"))smart_config.inflight_slices=(int)integer(value,1,512);
        else if(!strcmp(key,"--per-peer-blocks"))smart_config.max_peer_jobs=(int)integer(value,1,8);
        else if(!strcmp(key,"--piece-strategy")) {
            if(!strcmp(value,"sequential"))smart_config.piece_strategy=0;
            else if(!strcmp(value,"rarest"))smart_config.piece_strategy=1;
            else if(!strcmp(value,"fastest"))smart_config.piece_strategy=2;
            else if(!strcmp(value,"auto"))smart_config.piece_strategy=3;
            else{fprintf(stderr,"piece strategy invalid\n");return 2;}
        } else if(!strcmp(key,"--slice-strategy")) {
            if(!strcmp(value,"sequential"))smart_config.slice_strategy=0;
            else if(!strcmp(value,"interleave"))smart_config.slice_strategy=1;
            else if(!strcmp(value,"auto"))smart_config.slice_strategy=2;
            else{fprintf(stderr,"slice strategy invalid\n");return 2;}
        } else if(!strcmp(key,"--scheduler")) {
            if(!strcmp(value,"fifo"))smart_config.mode=SMART_FIFO;
            else if(!strcmp(value,"previous"))smart_config.mode=SMART_PREVIOUS;
            else if(!strcmp(value,"adaptive"))smart_config.mode=SMART_ADAPTIVE;
            else{fprintf(stderr,"scheduler: fifo|previous|adaptive\n");return 2;}
        } else{fprintf(stderr,"Unknown option: %s\n",key);return 2;}
    }
    if(!torrent){fprintf(stderr,"usage: %s [--threads auto|1..16] [--regular auto|0..32] [--priority-file priorities.tsv] torrent\n",argv[0]);return 2;}
    if(getenv("TTORRENT_PROGRESS"))setvbuf(stdout,NULL,_IOLBF,0);
    if(parse_metafile((char *)torrent)||create_files()||create_bitfield()||create_btcache())return 1;
    int result=download_intelligent();cleanup_threaded_download();return result;
}
