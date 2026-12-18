#ifndef SMART_POLICY_H
#define SMART_POLICY_H
#include "peer.h"

enum { SMART_FIFO, SMART_PREVIOUS, SMART_ADAPTIVE };
typedef struct {
    int mode, threads, auto_threads, regular, auto_regular, optimistic;
    int priorities, exploration, checkpoint_all;
    int speed_adaptive,download_peers,active_blocks,inflight_slices,piece_strategy,slice_strategy,max_peer_jobs;
    double thread_epoch, choke_epoch, seed_seconds, stall_seconds;
    const char *priority_path;
    const char *neural_prior_path;
    unsigned int seed, upload_limit;
} SmartConfig;
typedef struct SmartPolicy SmartPolicy;
extern SmartPolicy *smart_policy;
extern SmartConfig smart_config;

double smart_clock(void);
int smart_init(void);
void smart_free(void);
void smart_register(Peer *peer);
void smart_disconnect(Peer *peer);
void smart_received(Peer *peer, int piece, int begin, int length);
void smart_sent(Peer *peer, unsigned int payload_bytes);
void smart_verified(int piece);
void smart_rejected(int piece);
int smart_request(Peer *peer);
int smart_tick(double now, int workers);
int smart_stalled(Peer *peer, double now);
int smart_regular_slots(void);
int smart_initial_workers(void);
int smart_priority_of_piece(int piece);
/* Pure overlap function, shared by the runtime and the boundary tests. */
int smart_overlap_priority(long long begin, long long end,
                           const long long *ends, const int *priorities, int count);
#endif
