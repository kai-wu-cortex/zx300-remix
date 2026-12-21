/* SPDX-License-Identifier: MIT. Lab fixtures only. */
static bool publish(int input,int dest,struct stream_ranges *m,uint32_t at){
    static unsigned char bytes[STREAM_BLOCK];
    if(at>=m->total||at%STREAM_BLOCK)return false;
    uint32_t n=m->total-at;
    if(n>STREAM_BLOCK)n=STREAM_BLOCK;
    if(pread(input,bytes,n,at)!=(ssize_t)n||pwrite(dest,bytes,n,at)!=(ssize_t)n)return false;
    ranges_mark(m,at,at+n);
    uint32_t prefix=(uint32_t)ranges_end(m,0);
    char state[64];
    int count=snprintf(state,sizeof(state),"%u %u %d\n",prefix,m->total,prefix==m->total);
    return ranges_save(DATA,m)&&ranges_write(DATA,".state",state,(size_t)count);
}
