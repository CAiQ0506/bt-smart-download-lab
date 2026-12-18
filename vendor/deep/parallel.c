#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "parallel.h"
#include "bitfield.h"
#include "bt_hash.h"
#include "data.h"
#include "message.h"
#include "parse_metafile.h"
#include "peer.h"
#include "policy.h"
#include "torrent.h"
#include "tracker.h"
#include "smart_policy.h"

#define MAX_ENDPOINTS 64
#define HTTP_LIMIT (1024 * 1024)
extern Bitmap *bitmap;
extern int download_piece_num, *fds, fds_len;
extern Peer *peer_head;
extern int threaded_download;

typedef struct {
    pthread_mutex_t core;
    atomic_int stop;
    Peer *peers[MAX_ENDPOINTS];
    unsigned int count, next, alive;
    int checkpoint;
} DownloadPool;
typedef struct { DownloadPool *pool; unsigned int id; } Worker;
/* Signal cancellation is also read by workers, so sig_atomic_t alone is not
 * enough. This target requires lock-free atomics usable in a signal handler. */
#if ATOMIC_INT_LOCK_FREE != 2
#error "Threaded cancellation requires lock-free atomic_int"
#endif
static atomic_int interrupted;

static void request_stop(int signal_number) { (void)signal_number; atomic_store_explicit(&interrupted, 1, memory_order_relaxed); }
static int stopping(DownloadPool *pool) { return atomic_load_explicit(&interrupted, memory_order_relaxed) || (pool && atomic_load(&pool->stop)); }
static double now_seconds(void) {
    struct timespec value;
    clock_gettime(CLOCK_MONOTONIC, &value);
    return value.tv_sec + value.tv_nsec / 1e9;
}
static int wait_socket(int fd, short events, double deadline, DownloadPool *pool) {
    while (!stopping(pool) && now_seconds() < deadline) {
        struct pollfd descriptor = { fd, events, 0 };
        int result = poll(&descriptor, 1, 100);
        if (result < 0 && errno == EINTR) continue;
        if (result < 0) return -1;
        if (result && (descriptor.revents & events)) return 0;
        if (result && (descriptor.revents & (POLLERR | POLLHUP | POLLNVAL))) return -1;
    }
    return -1;
}
static int connect_host(const char *host, unsigned short port, DownloadPool *pool) {
    char service[8];
    struct addrinfo hints = {0}, *addresses = NULL;
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    snprintf(service, sizeof(service), "%u", port);
    if (getaddrinfo(host, service, &hints, &addresses)) return -1;
    int fd = -1;
    for (struct addrinfo *address = addresses; address && !stopping(pool); address = address->ai_next) {
        fd = socket(address->ai_family, address->ai_socktype, address->ai_protocol);
        if (fd < 0) continue;
        int flags = fcntl(fd, F_GETFL, 0);
        if (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) { close(fd); fd = -1; continue; }
        int result = connect(fd, address->ai_addr, address->ai_addrlen);
        if (result && errno != EINPROGRESS) { close(fd); fd = -1; continue; }
        if (result && wait_socket(fd, POLLOUT, now_seconds() + 5, pool)) { close(fd); fd = -1; continue; }
        int error = 0;
        socklen_t size = sizeof(error);
        if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &size) || error) { close(fd); fd = -1; continue; }
        break;
    }
    freeaddrinfo(addresses);
    return fd;
}
static int send_all(int fd, const char *bytes, size_t size) {
    double deadline = now_seconds() + 5;
    while (size) {
        ssize_t sent = send(fd, bytes, size, 0);
        if (sent < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) {
            if (wait_socket(fd, POLLOUT, deadline, NULL)) return -1;
            continue;
        }
        if (sent <= 0) return -1;
        bytes += sent;
        size -= (size_t)sent;
    }
    return 0;
}

/* Bounded bencode reader: compact IPv4 peers are taken only from the root key. */
static const unsigned char *read_string(const unsigned char *p, const unsigned char *end,
                                         const unsigned char **value, size_t *size) {
    size_t length = 0;
    if (p == end || *p < '0' || *p > '9') return NULL;
    while (p < end && *p >= '0' && *p <= '9') {
        if (length > HTTP_LIMIT / 10) return NULL;
        length = length * 10 + (*p++ - '0');
    }
    if (p == end || *p++ != ':' || length > (size_t)(end - p)) return NULL;
    *value = p; *size = length;
    return p + length;
}
static const unsigned char *skip_value(const unsigned char *p, const unsigned char *end, unsigned int depth) {
    if (p == end || depth > 32) return NULL;
    if (*p >= '0' && *p <= '9') { const unsigned char *value; size_t size; return read_string(p, end, &value, &size); }
    if (*p == 'i') { for (++p; p < end; ++p) if (*p == 'e') return p + 1; return NULL; }
    if (*p != 'd' && *p != 'l') return NULL;
    for (++p; p < end && *p != 'e';) { p = skip_value(p, end, depth + 1); if (!p) return NULL; }
    return p < end ? p + 1 : NULL;
}
static int add_compact_peers(DownloadPool *pool, const unsigned char *p, size_t size) {
    const unsigned char *end = p + size;
    if (p == end || *p++ != 'd') return -1;
    while (p < end && *p != 'e') {
        const unsigned char *key, *value;
        size_t key_size, value_size;
        p = read_string(p, end, &key, &key_size);
        if (!p) return -1;
        if (key_size == 5 && !memcmp(key, "peers", 5)) {
            if (!read_string(p, end, &value, &value_size) || value_size % 6) return -1;
            for (size_t offset = 0; offset < value_size && pool->count < MAX_ENDPOINTS; offset += 6) {
                char ip[INET_ADDRSTRLEN];
                unsigned short port = (unsigned short)((value[offset + 4] << 8) | value[offset + 5]);
                if (!port || !inet_ntop(AF_INET, value + offset, ip, sizeof(ip))) continue;
                int duplicate = 0;
                for (unsigned int i = 0; i < pool->count; ++i)
                    if (pool->peers[i]->port == port && !strcmp(pool->peers[i]->ip, ip)) duplicate = 1;
                if (duplicate) continue;
                Peer *peer = add_peer_node();
                if (!peer) return -1;
                strcpy(peer->ip, ip); peer->port = port; peer->state = CLOSING;
                pool->peers[pool->count++] = peer;
            }
            return 0;
        }
        p = skip_value(p, end, 0);
        if (!p) return -1;
    }
    return -1;
}
static int discover_peers(DownloadPool *pool) {
    for (Announce_list *tracker = announce_list_head; tracker && !stopping(pool); tracker = tracker->next) {
        if (strncmp(tracker->announce, "http://", 7)) continue;
        char host[128], request[4096], encoded_hash[100], encoded_id[100];
        unsigned short port;
        if (get_tracker_name(tracker, host, sizeof(host)) || get_tracker_port(tracker, &port)) continue;
        const char *path = strchr(tracker->announce + 7, '/');
        if (!path) path = "/announce";
        http_encode(info_hash, 20, encoded_hash, sizeof(encoded_hash));
        http_encode(peer_id, 20, encoded_id, sizeof(encoded_id));
        int length = snprintf(request, sizeof(request),
            "GET %s%cinfo_hash=%s&peer_id=%s&port=33550&uploaded=0&downloaded=0&left=%lld&compact=1&numwant=64 HTTP/1.0\r\nHost: %s\r\nConnection: close\r\n\r\n",
            path, strchr(path, '?') ? '&' : '?', encoded_hash, encoded_id, file_length, host);
        if (length < 0 || (size_t)length >= sizeof(request)) continue;
        int fd = connect_host(host, port, pool);
        if (fd < 0) continue;
        char *response = malloc(HTTP_LIMIT + 1);
        size_t used = 0;
        int valid = response && !send_all(fd, request, (size_t)length);
        double deadline = now_seconds() + 10;
        while (valid && used < HTTP_LIMIT && !wait_socket(fd, POLLIN, deadline, pool)) {
            ssize_t count = recv(fd, response + used, HTTP_LIMIT - used, 0);
            if (count < 0 && (errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK)) continue;
            if (count <= 0) break;
            used += (size_t)count; response[used] = 0;
            char *body = strstr(response, "\r\n\r\n");
            char *header = strstr(response, "Content-Length:");
            if (body && header && header < body) {
                unsigned long content_length;
                if (sscanf(header, "Content-Length: %lu", &content_length) == 1 &&
                    content_length <= HTTP_LIMIT && used >= (size_t)(body + 4 - response) + content_length) break;
            }
        }
        close(fd);
        if (valid && used) {
            response[used] = 0;
            char *body = strstr(response, "\r\n\r\n");
            if (body && (!strncmp(response, "HTTP/1.0 200", 12) || !strncmp(response, "HTTP/1.1 200", 12)))
                add_compact_peers(pool, (unsigned char *)body + 4, used - (size_t)(body + 4 - response));
        }
        free(response);
        if (pool->count) return 0;
    }
    fprintf(stderr, "No usable compact IPv4 peers from HTTP Tracker\n");
    return -1;
}

static int checkpoint_bitmap(void) {
    static unsigned char *persisted=NULL;
    char name[64], pending[80];
    snprintf(name, sizeof(name), "%d_bitmap", pieces_length);
    snprintf(pending, sizeof(pending), "%s.tmp", name);
    long long file_start=0;
    Files single={.length=file_length,.next=NULL};
    Files *file=multi_file?files_head:&single;
    for(int i=0;i<fds_len && file;i++,file=file->next) {
        long long file_end=file_start+file->length;
        int dirty=!persisted||smart_config.checkpoint_all;
        for(long long offset=file_start;!dirty && offset<file_end;) {
            int piece=(int)(offset/piece_length);
            unsigned char mask=(unsigned char)(128u>>(piece%8));
            if((bitmap->bitfield[piece/8]&mask) && !(persisted[piece/8]&mask))dirty=1;
            offset=(long long)(piece+1)*piece_length;
        }
        if(dirty && fdatasync(fds[i]))return -1;
        file_start=file_end;
    }
    int fd = open(pending, O_CREAT | O_TRUNC | O_WRONLY, 0666);
    if (fd < 0) return -1;
    size_t left = (size_t)bitmap->bitfield_length;
    const unsigned char *p = bitmap->bitfield;
    while (left) {
        ssize_t count = write(fd, p, left);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) { close(fd); unlink(pending); return -1; }
        p += count; left -= (size_t)count;
    }
    int result = fsync(fd);
    if (close(fd)) result = -1;
    if (!result && rename(pending, name)) result = -1;
    if(!result) {
        if(!persisted)persisted=malloc((size_t)bitmap->bitfield_length);
        if(!persisted)return -1;
        memcpy(persisted,bitmap->bitfield,(size_t)bitmap->bitfield_length);
    }
    if (result) unlink(pending);
    return result;
}
static int read_saved_piece(int index, unsigned char *buffer, size_t size) {
    long long offset = (long long)index * piece_length;
    Files single = { .length = file_length, .next = NULL };
    Files *file = multi_file ? files_head : &single;
    for (int i = 0; file && size; file = file->next, ++i) {
        if (offset >= file->length) { offset -= file->length; continue; }
        size_t count = (size_t)(file->length - offset);
        if (count > size) count = size;
        size_t done = 0;
        while (done < count) {
            ssize_t got = pread(fds[i], buffer + done, count - done, offset + (off_t)done);
            if (got < 0 && errno == EINTR) continue;
            if (got <= 0) return -1;
            done += (size_t)got;
        }
        buffer += count; size -= count; offset = 0;
    }
    return size ? -1 : 0;
}
static int recheck_saved_pieces(void) {
    unsigned char *buffer = malloc((size_t)piece_length);
    if (!buffer) return -1;
    download_piece_num = 0;
    for (int index = 0; index < bitmap->valid_length; ++index) {
        if (get_bit_value(bitmap, index) != 1) continue;
        long long remaining = file_length - (long long)index * piece_length;
        size_t size = remaining < piece_length ? (size_t)remaining : (size_t)piece_length;
        unsigned char hash[20];
        if (read_saved_piece(index, buffer, size) || !SHA1(buffer, size, hash) || memcmp(hash, pieces + index * 20, 20))
            bitmap->bitfield[index / 8] &= (unsigned char)~(128u >> (index % 8));
        else ++download_piece_num;
    }
    free(buffer);
    return checkpoint_bitmap();
}

static void *download_worker(void *argument) {
    Worker *worker = argument;
    DownloadPool *pool = worker->pool;
    for (;;) {
        pthread_mutex_lock(&pool->core);
        Peer *peer = NULL;
        if (!stopping(pool) && pool->next < pool->count) peer = pool->peers[pool->next++];
        pthread_mutex_unlock(&pool->core);
        if (!peer) break;
        int fd = connect_host(peer->ip, peer->port, pool);
        if (fd < 0) continue;
        pthread_mutex_lock(&pool->core);
        peer->socket = fd; peer->state = INITIAL;
        peer->start_timestamp = peer->recet_timestamp = time(NULL);
        printf("BT_WORKER %u %lu %s %u\n", worker->id, (unsigned long)pthread_self(), peer->ip, peer->port);
        fflush(stdout);
        pthread_mutex_unlock(&pool->core);
        unsigned char receive_buffer[MSG_SIZE], send_buffer[MSG_SIZE];
        while (!stopping(pool)) {
            pthread_mutex_lock(&pool->core);
            if (download_piece_num == pieces_length / 20) atomic_store(&pool->stop, 1);
            if (stopping(pool) || peer->state == CLOSING) { pthread_mutex_unlock(&pool->core); break; }
            if (peer->state == DATA && !peer->Request_piece_head && is_interested(&peer->bitmap, bitmap) == 0) {
                pthread_mutex_unlock(&pool->core); break;
            }
            prepare_send_have_msg();
            if (peer->state == DATA && !peer->peer_choking && !peer->Request_piece_head)
                create_req_slice_msg(peer);
            if (!peer->msg_copy_len) {
                create_response_message(peer);
                if (peer->state == CLOSING) { fd = -1; pthread_mutex_unlock(&pool->core); break; }
                memcpy(peer->out_msg_copy, peer->out_msg, (size_t)peer->msg_len);
                peer->msg_copy_len = peer->msg_len; peer->msg_copy_index = 0; peer->msg_len = 0;
            }
            int outgoing = peer->msg_copy_len, room = MSG_SIZE - peer->buff_len;
            memcpy(send_buffer, peer->out_msg_copy + peer->msg_copy_index, (size_t)outgoing);
            pthread_mutex_unlock(&pool->core);
            /* Blocking readiness and socket I/O never hold the shared core lock. */
            struct pollfd descriptor = { fd, POLLIN | (outgoing ? POLLOUT : 0), 0 };
            int ready = poll(&descriptor, 1, 100);
            if (ready < 0 && errno == EINTR) continue;
            if (ready < 0) break;
            if (!ready) continue;
            if (descriptor.revents & POLLOUT) {
                ssize_t sent = send(fd, send_buffer, (size_t)outgoing, 0);
                if (sent > 0) {
                    pthread_mutex_lock(&pool->core);
                    peer->msg_copy_index += (int)sent; peer->msg_copy_len -= (int)sent;
                    peer->recet_timestamp = time(NULL);
                    pthread_mutex_unlock(&pool->core);
                } else if (sent < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) break;
            }
            if (descriptor.revents & POLLIN) {
                if (room <= 0) break;
                ssize_t got = recv(fd, receive_buffer, (size_t)room, 0);
                if (!got) break;
                if (got < 0) { if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) continue; break; }
                pthread_mutex_lock(&pool->core);
                unsigned int old_bytes = peer->down_total;
                memcpy(peer->in_buff + peer->buff_len, receive_buffer, (size_t)got);
                peer->buff_len += (int)got;
                int complete_bytes = 0;
                int complete = is_complete_message((unsigned char *)peer->in_buff, peer->buff_len, &complete_bytes);
                if (complete == 1) parse_response(peer);
                else if (complete_bytes > 0) parse_response_uncomplete_msg(peer, complete_bytes);
                if (old_bytes != peer->down_total) {
                    printf("BT_WORKER_BYTES %u %u\n", worker->id, peer->down_total); fflush(stdout);
                }
                if (download_piece_num != pool->checkpoint) {
                    if (checkpoint_bitmap()) { fprintf(stderr, "Cannot persist verified checkpoint\n"); atomic_store(&pool->stop, 1); }
                    pool->checkpoint = download_piece_num;
                }
                int closed_by_parser = peer->state == CLOSING;
                pthread_mutex_unlock(&pool->core);
                if (closed_by_parser) { fd = -1; break; }
            }
            if (descriptor.revents & (POLLERR | POLLHUP | POLLNVAL)) break;
        }
        pthread_mutex_lock(&pool->core);
        clear_btcache_before_peer_close(peer);
        cancel_request_list(peer); cancel_requested_list(peer);
        peer->state = CLOSING; peer->socket = -1;
        pthread_mutex_unlock(&pool->core);
        if (fd >= 0) close(fd);
    }
    pthread_mutex_lock(&pool->core);
    --pool->alive;
    printf("BT_WORKER_DONE %u\n", worker->id); fflush(stdout);
    pthread_mutex_unlock(&pool->core);
    return NULL;
}

int download_with_threads(unsigned int workers) {
    if (!workers || workers > 16 || piece_length <= 0 || pieces_length <= 0) return 1;
    atomic_store(&interrupted, 0);
    struct sigaction action = {0};
    action.sa_handler = request_stop; sigemptyset(&action.sa_mask);
    sigaction(SIGINT, &action, NULL); sigaction(SIGTERM, &action, NULL);
    signal(SIGPIPE, SIG_IGN);
    DownloadPool pool = { .core = PTHREAD_MUTEX_INITIALIZER };
    atomic_init(&pool.stop, 0);
    threaded_download = 1;
    if (recheck_saved_pieces()) { fprintf(stderr, "Cannot validate checkpoint\n"); return 1; }
    pool.checkpoint = download_piece_num;
    if (download_piece_num == pieces_length / 20) { puts("++++++ All Files Downloaded Successfully +++++"); return 0; }
    if (discover_peers(&pool)) return interrupted ? 130 : 1;
    if (workers > pool.count) workers = pool.count;
    pthread_t threads[16]; Worker arguments[16]; unsigned int created = 0;
    for (unsigned int i = 0; i < workers; ++i) {
        arguments[i] = (Worker){ &pool, i };
        pthread_mutex_lock(&pool.core); ++pool.alive; pthread_mutex_unlock(&pool.core);
        if (pthread_create(&threads[created], NULL, download_worker, &arguments[i])) {
            pthread_mutex_lock(&pool.core); --pool.alive; pthread_mutex_unlock(&pool.core);
        } else ++created;
    }
    time_t last_rate = time(NULL), last_optimistic = last_rate;
    pthread_mutex_lock(&pool.core);
    int previous_count = download_piece_num;
    pthread_mutex_unlock(&pool.core);
    double last_progress = now_seconds();
    while (created && !stopping(&pool)) {
        pthread_mutex_lock(&pool.core);
        int alive = pool.alive, finished = download_piece_num == pieces_length / 20;
        if (download_piece_num != previous_count) { previous_count = download_piece_num; last_progress = now_seconds(); }
        time_t current_time = time(NULL);
        if (current_time - last_rate >= 10) { compute_rate(); select_unchoke_peer(); last_rate = current_time; }
        if (current_time - last_optimistic >= 30) { select_optunchoke_peer(); last_optimistic = current_time; }
        pthread_mutex_unlock(&pool.core);
        if (!alive || finished || now_seconds() - last_progress > 180) { atomic_store(&pool.stop, 1); break; }
        struct timespec pause = {0, 100000000}; nanosleep(&pause, NULL);
    }
    atomic_store(&pool.stop, 1);
    for (unsigned int i = 0; i < created; ++i) pthread_join(threads[i], NULL);
    int complete = download_piece_num == pieces_length / 20;
    int persisted = checkpoint_bitmap();
    pthread_mutex_destroy(&pool.core);
    if (complete && !persisted) puts("++++++ All Files Downloaded Successfully +++++");
    else fprintf(stderr, "Incomplete threaded download: %d/%d pieces\n", download_piece_num, pieces_length / 20);
    return interrupted ? 130 : complete && !persisted ? 0 : 1;
}

void cleanup_threaded_download(void) {
    for (int i = 0; i < fds_len; ++i) close(fds[i]);
    release_memory_in_parse_metafile(); release_memory_in_bitfield();
    release_memory_in_btcache(); release_memory_in_peer(); release_memory_in_torrent();
}

#include <math.h>
#include "smart_engine.inc"
