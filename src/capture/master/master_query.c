/* Fixed read-only status query for the master-reference hardware trial.
 * Request F0 52 00 00 6F 07 <token> F7 over the Editor port; reply 6E 07.
 * Linked only into trial builds; it changes no state. */
#include "master_ref.h"
#include "stock.h"
#include "../retention.h"
#define VALUES 39u
extern uint32_t sa_toggles __attribute__((weak)),sa_refused __attribute__((weak));
#ifdef PANEL_DIAG
/* Schema 6 (experiment 37): the panel switch diagnostics replace the AUX gain
 * rows: chain mode, chain toggles and refusals, the ticks when Main first
 * received and the mixer first issued a gain request, the worker's first
 * poll, longest poll interval and polls over 100 ms apart, the ring index,
 * then pd_counts (2 holds x 9) and pd_ring (32). */
#define SCHEMA 6u
extern uint32_t mr_chain_toggles,mr_chain_refused,mr_main_ready,sa_first_ramp __attribute__((weak));
extern uint32_t pd_counts[2][9],pd_ring[32],pd_ring_next,pd_max_interval,pd_first_poll,pd_slow_polls;
#define AUX_WORDS (9u+18u+32u)
static uint32_t extra(uint32_t i) {
    uint32_t head[9]={CHAIN_MODE[0]|CHAIN_MODE[1]<<8,mr_chain_toggles,mr_chain_refused,mr_main_ready,
                      &sa_first_ramp?sa_first_ramp:0,pd_first_poll,pd_max_interval,pd_slow_polls,pd_ring_next};
    return i<9u?head[i]:i<27u?pd_counts[(i-9u)/9u][(i-9u)%9u]:pd_ring[i-27u];
}
#elif defined(FLASH_DIAG)
/* Schema 7 (experiment 39): the chain and anchor state and the flash-read
 * counters replace the AUX gain rows. */
#define SCHEMA 7u
extern uint32_t mr_main_ready;
extern MasterRef *mr_state;
KEEP uint32_t mq_flash_reads,mq_flash_refused;
#define AUX_WORDS 10u
static uint32_t extra(uint32_t i) {
    const MasterRef *g=__atomic_load_n(&mr_state,__ATOMIC_ACQUIRE);
    uint32_t w[10]={CHAIN_MODE[0]|CHAIN_MODE[1]<<8,mr_main_ready,g?g->anchor_pending:0,g?g->anchor_existed:0,
        g?g->anchor_created:0,g?g->anchor_failed:0,g?g->anchor_listed:0,g?g->anchor_status:0,mq_flash_reads,mq_flash_refused};
    return w[i];
}
/* Kind 8: read-only flash read through the stock serial-flash read 0x8001aee8
 * (offset, destination, length; it waits for the chip to be idle first).
 * Request F0 52 00 00 6F 08 <token> <offset: 4 x 7 bits> <length: 2 x 7 bits> F7,
 * length 1-256; reply F0 52 00 00 6E 08 <token> <offset> <length> <status>
 * <data, 7 bytes per 8: a byte of top bits, then the 7 low parts> F7.
 * Status 0 read, 1 bad request, 2 refused (the recorder records, plays or is
 * busy), 3 the read failed. */
#define FLASH_READ ((int32_t (*)(uint32_t,void*,uint32_t))AT(0x8001aee9u,0x8001b299u))
#define FLASH_CHUNK 256u
static void cache_lines(const void *p,uint32_t n) {   /* clean and invalidate */
    uint32_t a=(uint32_t)p&~31u,end=((uint32_t)p+n+31u)&~31u;
    __asm__ volatile("dsb":::"memory");
    for(;a<end;a+=32)*(volatile uint32_t *)0xe000ef70u=a;
    __asm__ volatile("dsb\n\tisb":::"memory");
}
static uint32_t flash_query(const uint8_t *p) {
    static _Alignas(32) uint8_t data[FLASH_CHUNK];
    static uint8_t reply[14+(FLASH_CHUNK+6u)/7u*8u+1u];
    uint32_t off=p[7]|p[8]<<7|p[9]<<14|(uint32_t)p[10]<<21,n=p[11]|p[12]<<7,status=0,len=14;
    if(!n || n>FLASH_CHUNK || off+n>0x400000u)status=1;
    else if(REC_STATE==1 || REC_STATE==2 || W(AT(0x80578ec0u,0x80465ec0u))){status=2;mq_flash_refused++;}
    else {
        cache_lines(data,FLASH_CHUNK);
        status=FLASH_READ(off,data,n)?3:0;
        cache_lines(data,FLASH_CHUNK);
        if(!status)mq_flash_reads++;
    }
    for(uint32_t i=0;i<13;i++)reply[i]=p[i];
    reply[4]=0x6e;reply[13]=(uint8_t)status;
    if(!status)for(uint32_t i=0;i<n;i+=7) {
        uint8_t *group=reply+len,top=0;len++;
        for(uint32_t k=0;k<7 && i+k<n;k++){top|=(uint8_t)((data[i+k]>>7)<<k);reply[len++]=data[i+k]&127;}
        *group=top;
    }
    reply[len++]=0xf7;
    ((void (*)(const uint8_t*,uint32_t,uint32_t))AT(0x80031649u,0x80031b71u))(reply,len,2);
    return 1;
}
#elif defined(STACK_DIAG)
/* Schema 8 (experiment 42): task stack headroom replaces the AUX gain rows.
 * The stock kernel fills each task's stack with A5 bytes when it creates the
 * task, so the bytes at the bottom still unwritten are the task's headroom
 * so far: RecPlayCtl, Main, MidiSettingRcvMsg (the query's own task) and the
 * worker (its own paint counts as unwritten too). Then, per hook, the least
 * stack it found free below its own frame and the task it ran on (1 RecPlayCtl,
 * 2 Main, 3 MidiSettingRcvMsg, 4 the worker, 0 none or another). */
#define SCHEMA 8u
extern MasterRef *mr_state;
#define TASKS 4u
#define AUX_WORDS (TASKS+2u*SD_HOOKS)
#define TCB_STACK(t) W((t)+0x30u)    /* lowest address of the task's stack */
#define TCB_TOP(t) W((t)+0x64u)      /* its initial top */
#define STOCK_FILL 0xa5a5a5a5u
static const uint32_t SLOTS[3]={AT(0x80446dc0u,0x80333dc0u),AT(0x80446da4u,0x80333da4u),AT(0x80446db0u,0x80333db0u)};   /* RecPlayCtl, Main, MidiSettingRcvMsg handles */
static uint32_t task_of(uint32_t i) {
    if(i<3u)return W(SLOTS[i]);
    const MasterRef *g=LD(&mr_state);return g?g->task:0;
}
static uint32_t headroom(uint32_t tcb) {
    if(!tcb)return 0;
    const volatile uint32_t *p=(const volatile uint32_t *)TCB_STACK(tcb),*top=(const volatile uint32_t *)TCB_TOP(tcb),*low=p;
    if(!p || !top)return 0;
    while(p<top && (*p==STOCK_FILL || *p==MR_STACK_PAINT))p++;
    return (uint32_t)p-(uint32_t)low;
}
static uint32_t extra(uint32_t i) {
    if(i<TASKS)return headroom(task_of(i));
    i-=TASKS;
    if(!(i&1u))return sd_free[i>>1];
    uint32_t tcb=sd_task[i>>1];
    for(uint32_t t=0;t<TASKS;t++)if(tcb && task_of(t)==tcb)return t+1u;
    return 0;
}
#else
#define SCHEMA 5u
#define AUX_WORDS 20u
#define AUX_GAINS ((volatile const uint32_t *)(AT(0x20010a48u,0x20010a48u)+0x5e84u))   /* AUX1 then AUX2 rows, raw floats */
#endif
#define PAD_WORDS 4u     /* per pad: 16 characters, four 7-bit characters per word */
#define PATH_WORDS (MR_PADS*PAD_WORDS)
extern MasterRef *mr_state;
extern uint32_t mr_startup_status;
#ifdef MR_STACK_PAINT
extern uint32_t *mr_stack_low,*mr_stack_high;
/* Bytes below the worker's entry frame that have been written at least once. */
static uint32_t stack_used(void) {
    uint32_t *high=LD(&mr_stack_high),*low=mr_stack_low,*p=low;
    if(!high)return 0;
    while(p<high && *p==MR_STACK_PAINT)p++;
    return (uint32_t)high-(uint32_t)p+128u;
}
#else
static uint32_t stack_used(void){return 0;}
#endif
/* Word i of the reply: five 7-bit groups, low first. */
static void encode(uint8_t *reply,uint32_t i,uint32_t v) {
    for(uint32_t j=0;j<5;j++){reply[7+5*i+j]=v&127;v>>=7;}
}
KEEP uint32_t mr_query(const uint8_t *packet) {
    const uint8_t *p=packet+4;
#ifdef FLASH_DIAG
    if(*(const uint32_t*)packet==14 && p[0]==0xf0 && p[1]==0x52 && !p[2] && !p[3] && p[4]==0x6f && p[5]==8 &&
       p[13]==0xf7 && *(volatile const uint8_t*)AT(0x80629b60u,0x80516b60u)==2) {
        for(uint32_t i=6;i<13;i++)if(p[i]>127)return 0;
        uint32_t ipsr;__asm__ volatile("mrs %0,ipsr":"=r"(ipsr));if(ipsr)return 0;
        return flash_query(p);
    }
#endif
    if(*(const uint32_t*)packet!=8 || p[0]!=0xf0 || p[1]!=0x52 || p[2] || p[3] ||
       p[4]!=0x6f || p[5]!=7 || p[6]>127 || p[7]!=0xf7 ||
       *(volatile const uint8_t*)AT(0x80629b60u,0x80516b60u)!=2)return 0;
    uint32_t ipsr;__asm__ volatile("mrs %0,ipsr":"=r"(ipsr));if(ipsr)return 0;
    SD_NOTE(SD_QUERY);
    const MasterRef *g=LD(&mr_state);
#define F(x) (g?(x):0)
    /* Words are encoded straight into the reply, on the parser's 4 KiB
     * MidiSettingRcvMsg stack; the larger diagnostic replies live in the
     * globals instead (docs/research/task_stack_findings.txt). */
#if defined(PANEL_DIAG) || defined(FLASH_DIAG) || defined(STACK_DIAG)
    static uint8_t reply[8+5*(VALUES+AUX_WORDS+PATH_WORDS)];
#else
    uint8_t reply[8+5*(VALUES+AUX_WORDS+PATH_WORDS)];
#endif
    uint32_t values[VALUES]={SCHEMA,0x4c4d01,mr_startup_status,F(g->task),
        F(LD(&g->admitted)),F(LD(&g->stopped)),F(LD(&g->stock_recording)),F(g->stop_faults),
        F(LD(&g->revoked)),F(g->revoke_packet),F(LD(&g->file_open)),F(g->polls),
        F(g->checked),F(g->refused),F(g->last_status),F(g->master_bytes),
        F(LD(&g->handoff_state)),F(g->handoff_result),F(g->handoff_serial),F(g->handoff_posts),
        stack_used(),W(AT(0x801f9020u,0x800e6030u)),W(AT(0x801f9024u,0x800e6034u)),W(AT(0x801f9050u,0x800e6060u)),W(0xe000ed14u),
        /* Published bounds, read back from the scatter records that placed them. */
        W(AT(0x800a6930u,0x800a8014u)),W(AT(0x800a6930u,0x800a8014u))+W(AT(0x800a6934u,0x800a8018u)),W(AT(0x800a6940u,0x800a8024u)),W(AT(0x800a6940u,0x800a8024u))+W(AT(0x800a6944u,0x800a8028u)),
        W(AT(0x80578ec0u,0x80465ec0u)),F(g->chain_mask),
        F(g->history_written),F(g->history_failed),F(g->history_status),F(g->history_entries),F(g->stop_played_count),
        AUX_MODE[0]|AUX_MODE[1]<<8,&sa_toggles?sa_toggles:0xffffffffu,&sa_refused?sa_refused:0xffffffffu};
#undef F
    for(uint32_t i=0;i<VALUES;i++)encode(reply,i,values[i]);
#if defined(PANEL_DIAG) || defined(FLASH_DIAG) || defined(STACK_DIAG)
    for(uint32_t i=0;i<AUX_WORDS;i++)encode(reply,VALUES+i,extra(i));
#else
    for(uint32_t i=0;i<AUX_WORDS;i++)encode(reply,VALUES+i,AUX_GAINS[i]);
#endif
    /* Each pad's saved path as the stock loader left it: the take folder of
     * a take master, else '#' and the file name. Non-ASCII ends a name. */
    for(uint32_t p=0;p<MR_PADS;p++) {
        const volatile uint16_t *path=CONFIG_PATH(p);
        uint32_t start=0,end=0,take=1;
        static const char recorder[]="A:\\RECORDER\\",master[]="\\MASTER.WAV";
        for(uint32_t i=0;recorder[i];i++)if(path[i]!=(uint16_t)recorder[i])take=0;
        while(end<0x104u && path[end])end++;
        /* A take exactly as the chain carries it: shorter than MR_PATH, ending \MASTER.WAV. */
        if(end>=MR_PATH || end<sizeof(master)-1)take=0;
        else for(uint32_t i=0;master[i];i++)if(path[end-(sizeof(master)-1)+i]!=(uint16_t)master[i])take=0;
        if(take){start=sizeof(recorder)-1;end=start;while(end<0x104u && path[end] && path[end]!='\\')end++;}
        else for(uint32_t i=0;i<end;i++)if(path[i]=='\\')start=i+1;
        uint32_t out[PAD_WORDS]={0};
        for(uint32_t k=0,i=start;k<PAD_WORDS*4u;k++) {
            uint32_t c=!take && !k?'#':i<end?path[i++]:0;
            if(c>127)break;
            out[k/4u]|=c<<(7u*(k%4u));
            if(!c)break;
        }
        for(uint32_t k=0;k<PAD_WORDS;k++)encode(reply,VALUES+AUX_WORDS+p*PAD_WORDS+k,out[k]);
    }
    reply[0]=0xf0;reply[1]=0x52;reply[2]=reply[3]=0;reply[4]=0x6e;reply[5]=7;reply[6]=p[6];
    reply[sizeof(reply)-1]=0xf7;
    ((void (*)(const uint8_t*,uint32_t,uint32_t))AT(0x80031649u,0x80031b71u))(reply,sizeof(reply),2);
    return 1;
}
