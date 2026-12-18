CC = gcc
CFLAGS = -Wall -g -DDEBUG -pthread
ifeq ($(shell uname -s),Darwin)
LDLIBS =
else
LDLIBS = -lcrypto
endif
LDLIBS += -pthread -lm

ttorrent: smart_main.o parallel.o smart_policy.o parse_metafile.o tracker.o bitfield.o message.o peer.o data.o policy.o torrent.o bterror.o log.o signal_hander.o bt_hash.o
	$(CC) $(LDFLAGS) -o $@ $^ $(LDLIBS)

test_client: tests/test_client.c smart_policy.o parse_metafile.o tracker.o bitfield.o message.o peer.o data.o policy.o torrent.o bterror.o log.o signal_hander.o bt_hash.o
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -I. -o $@ $^ $(LDLIBS)

.PHONY: clean test
test: test_smart
	./test_smart
clean:
	rm -f *.o ttorrent test_client test_smart

check-syntax:
	gcc -o nul -S ${CHK_SOURCES}

parallel.o: smart_engine.inc smart_policy.h
smart_policy.o: smart_policy.h

test_smart: tests/test_smart.c smart_policy.o parse_metafile.o tracker.o bitfield.o message.o peer.o data.o policy.o torrent.o bterror.o log.o signal_hander.o bt_hash.o
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -I. -o $@ $^ $(LDLIBS)
