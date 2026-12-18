#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bitfield.h"
#include "data.h"
#include "parallel.h"
#include "parse_metafile.h"
#include "policy.h"
#include "signal_hander.h"
#include "torrent.h"

int main(int argc, char *argv[])
{
    unsigned int workers = 4;
    char *metafile = NULL;
    if (argc == 2) metafile = argv[1];
    else if (argc == 3 && !strcmp(argv[1], "--legacy")) { workers = 0; metafile = argv[2]; }
    else if (argc == 4 && !strcmp(argv[1], "--threads")) {
        char *end = NULL;
        errno = 0;
        unsigned long value = strtoul(argv[2], &end, 10);
        if (!errno && end != argv[2] && !*end && value >= 1 && value <= 16) {
            workers = (unsigned int)value; metafile = argv[3];
        }
    }
    if (!metafile) {
        fprintf(stderr, "usage: %s [--threads 1..16 | --legacy] metafile\n", argv[0]);
        return 2;
    }
    if (!workers && set_signal_hander()) return 1;
    if (parse_metafile(metafile)) return 1;
    init_unchoke_peers();
    if (create_files() || create_bitfield() || create_btcache()) return 1;
    if (workers) {
        int result = download_with_threads(workers);
        cleanup_threaded_download();
        return result;
    }
    download_upload_with_peers();
    do_clear_work();
    return 0;
}
