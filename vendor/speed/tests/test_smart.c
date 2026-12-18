#include <assert.h>
#include <stdio.h>
#include "smart_policy.h"
int main(void) {
    const long long ends[]={7,20,20,33};const int weights[]={1,7,3,2};
    assert(smart_overlap_priority(0,7,ends,weights,4)==1);
    assert(smart_overlap_priority(7,8,ends,weights,4)==7);
    assert(smart_overlap_priority(0,16,ends,weights,4)==7);
    assert(smart_overlap_priority(20,33,ends,weights,4)==2);
    assert(smart_overlap_priority(33,34,ends,weights,4)==1);
    assert(smart_overlap_priority(19,21,ends,weights,4)==7);
    const int empty_high[]={1,1,7,1};
    assert(smart_overlap_priority(19,21,ends,empty_high,4)==1);
    assert(smart_overlap_priority(10,10,ends,weights,4)==1);
    puts("PASS smart priority: boundaries, cross-file piece, empty file, short tail");return 0;
}
