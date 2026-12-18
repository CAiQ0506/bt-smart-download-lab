#ifndef TTORRENT_PARALLEL_H
#define TTORRENT_PARALLEL_H

/* One network worker per active Peer, up to the requested pool size. */
int download_with_threads(unsigned int workers);
void cleanup_threaded_download(void);

#endif
