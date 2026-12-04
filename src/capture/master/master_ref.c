/* The pads reference the last ordinary takes' stock masters, for stock L6
 * v1.10. The recorder task notes the take folder at RecStop; a low-priority
 * worker waits for the recorder, checks the master and writes the take's
 * HISTORY.TXT (its only card writes); Main assigns the chain with the
 * Editor's select steps. */
#include <stddef.h>
#include "master_ref.h"
#include "stock.h"
#include "stereo_aux.h"
#ifdef USB_MODE_SWITCH
#include "usb_mode.h"
#endif
#include "../retention.h"


/* Stock recorder state. The take folder (A:\RECORDER\<take>, UTF-16) is
 * written only at record start (0x80022de0) and stays put until the next. */
#define TAKE_DIR ((const volatile uint16_t *)AT(0x8060ff80u,0x804fcf80u))
#define REC_STOP_RETURN AT(0x8004ba4du,0x8004d10du)   /* RecStop's call of the setter; PlayStop also calls it */
/* The take chain's on/off setting (CHAIN_MODE, stock.h): off until switched. */
#define CHAIN_ON_A 0xc3u
#define CHAIN_ON_B 0x3cu
#define SEL_EFX 6u
#define SEL_PAN 7u

typedef int32_t (*Open)(uint32_t*,const uint16_t*,uint32_t,uint32_t);
#define OPEN ((Open)AT(0x8005ffe9u,0x800616a9u))
#define CLOSE ((int32_t (*)(uint32_t))AT(0x8005c1f9u,0x8005d8b9u))
#define INFO ((int32_t (*)(uint32_t,uint32_t*))AT(0x8005ef41u,0x80060601u))
#define DELAY ((void (*)(uint32_t))AT(0x80074159u,0x80075819u))
#define ALLOC ((void *(*)(uint32_t))AT(0x8006de79u,0x8006f539u))
#define CREATE ((int32_t (*)(void (*)(void*),const char*,uint32_t,void*,uint32_t,uint32_t*))AT(0x80076c61u,0x80078321u))
#define RECEIVE ((int32_t (*)(uint32_t*))AT(0x80020691u,0x80020a41u))
/* Stock pad calls, as used by the Editor's select handler 0x80009ba0. */
#define LOOKUP ((int32_t (*)(uint32_t,const uint16_t*))AT(0x80008ec1u,0x80008ff1u))
#define LIST_FILE ((int32_t (*)(uint32_t,const uint16_t*,uint32_t))AT(0x80008dd9u,0x80008f09u))   /* add a name to a pad's file list */
#define PATH_OF ((const uint16_t *(*)(uint32_t,int32_t))AT(0x80008e89u,0x80008fb9u))
#define COUNT ((uint32_t (*)(uint32_t))AT(0x80008ee9u,0x80009019u))
#define VALIDATE ((uint32_t (*)(const uint16_t*,uint32_t,int32_t))AT(0x80009569u,0x80009699u))
#define PLAYING ((uint32_t (*)(uint32_t))AT(0x80002441u,0x80002441u))
#define STOP_PAD ((void (*)(uint32_t))AT(0x80002d09u,0x80002d99u))
#define ASSIGN ((void (*)(uint32_t,const uint16_t*,uint32_t,int32_t,uint32_t,uint32_t))AT(0x80008c69u,0x80008d99u))
#define RECORD_TARGET ((uint32_t (*)(void))AT(0x80034da9u,0x80036309u))
#define PENDING(p) B8(AT(0x8044337fu,0x8033037fu)+(p))  /* assignment queued, completion not yet handled (0x800060d0) */
#define ACTIVE(p) W(AT(0x20015e4cu,0x20015e4cu)+(p)*0x3cu) /* renderer: pad playing (read by 0x80018190) */
#define UNLINK ((int32_t (*)(const uint16_t*))AT(0x80061f79u,0x80063639u))
#define RETRY_POLLS 40u         /* about one second of worker polls */
#define POSTS 30u
#define READ ((int32_t (*)(uint32_t,void*,uint32_t,uint32_t*))AT(0x80060621u,0x80061ce1u))
#define WRITE ((int32_t (*)(uint32_t,const void*,uint32_t,uint32_t*))AT(0x800622b1u,0x80063971u))
#define RENAME ((int32_t (*)(const uint16_t*,const uint16_t*))AT(0x80060a19u,0x800620d9u))
#define EXISTS 0xffffd75bu
#define NOT_FOUND 0xffffd75au
#define HEAD 1024u              /* stock masters: fmt at 12, PAD, data at 902 */
#define MIN_FRAMES 96000u       /* 2 s at 48 kHz: shorter takes stay off the pads */

KEEP MasterRef *mr_state;    /* heap; published once the worker exists */
KEEP uint32_t mr_startup_status;
KEEP uint32_t mr_chain_toggles,mr_chain_refused;
KEEP const uint32_t mr_layout[]={sizeof(MasterRef),offsetof(MasterRef,revoked),offsetof(MasterRef,task),
    offsetof(MasterRef,handoff_state),offsetof(MasterRef,stop_path),offsetof(MasterRef,path),
    offsetof(MasterRef,posted_path),offsetof(MasterRef,next),offsetof(MasterRef,assigned),
    offsetof(MasterRef,played_open),offsetof(MasterRef,played),offsetof(MasterRef,history),sizeof(MrPlayed)};
static const uint16_t RECORDER[]=u"A:\\RECORDER\\";
static const uint16_t MASTER[]=u"\\MASTER.WAV";
static const uint16_t SPLIT[]=u"\\MASTER_01.WAV";   /* the second part of a split take */
static const uint16_t ANCHOR[]=u"MASTER.WAV";
static const uint16_t ANCHOR_PATH[]=u"A:\\SOUND_PAD\\PAD1\\MASTER.WAV";
static const uint16_t ANCHOR_TMP[]=u"A:\\SOUND_PAD\\PAD1\\MASTER.TMP";
#define ANCHOR_DIGIT 16u        /* index of the pad digit in ANCHOR_PATH */

static uint32_t interrupt(void) {uint32_t v;__asm__ volatile("mrs %0, ipsr":"=r"(v));return v;}
#ifdef STACK_DIAG
/* The stock kernel fills every task stack with A5 bytes when it creates the
 * task (0x80076c60), so the status query can read each task's headroom. This
 * adds the hooks' part: the least stack a hook found free below its own
 * frame (sp less the task's stack base, TCB+0x30), and the task it ran on. */
#define CURRENT_TCB W(AT(0x808e291cu,0x807cfd9cu))
KEEP uint32_t sd_free[SD_HOOKS],sd_task[SD_HOOKS];
KEEP void sd_note(uint32_t hook) {
    uint32_t sp;__asm__ volatile("mov %0, sp":"=r"(sp));
    if(interrupt() || hook>=SD_HOOKS)return;
    uint32_t tcb=CURRENT_TCB;if(!tcb)return;
    uint32_t free=sp-W(tcb+0x30u);
    if(!sd_task[hook] || free<sd_free[hook]){sd_free[hook]=free;sd_task[hook]=tcb;}
}
#endif
/* Equal strings of at most n units including the NUL. */
static int same16(const uint16_t *a,const uint16_t *b,uint32_t n) {
    for(uint32_t i=0;i<n;i++){if(a[i]!=b[i])return 0;if(!a[i])return 1;}
    return 0;
}
static int prefix16(const uint16_t *a,const uint16_t *prefix) {
    for(uint32_t i=0;prefix[i];i++)if(a[i]!=prefix[i])return 0;
    return 1;
}
/* Copy src (NUL-terminated) to dst at position at; 0 if it does not fit. */
static uint32_t append(uint16_t *dst,uint32_t at,const uint16_t *src) {
    for(uint32_t i=0;;i++) {
        if(at+i>=MR_PATH)return 0;
        dst[at+i]=src[i];
        if(!src[i])return at+i;
    }
}

/* ---- Take history: which pad files played during the take ---- */
/* Main (play hook) and the recorder (seed at admission). Main preempts the
 * recorder, never the reverse, so each append completes before the recorder
 * resumes; indexes are claimed atomically so both can append, and entries
 * carry the take's generation so a late one never lands in the next take. */
static void record_played(MasterRef *g,uint32_t pad,uint32_t gen) {
    const volatile uint16_t *src=CONFIG_PATH(pad);
    if(src[0]!='A' || src[1]!=':' || src[2]!='\\')return;   /* NO ASSIGN */
    /* A reassignment in flight may be rewriting the path: flag, do not guess. */
    if(PENDING(pad)){g->played_overflow=1;return;}
    uint32_t claimed=LD(&g->played_count);
    for(uint32_t i=0;i<claimed && i<MR_PLAYED;i++) {
        if(LD(&g->played[i].valid)!=gen)continue;
        uint32_t k=0;
        while(k<MR_LONG && g->played[i].path[k]==src[k] && src[k])k++;
        if(k<MR_LONG && g->played[i].path[k]==src[k])return;   /* already recorded */
    }
    uint32_t i=__atomic_fetch_add(&g->played_count,1,__ATOMIC_ACQ_REL);
    if(i>=MR_PLAYED){g->played_overflow=1;return;}
    uint32_t k=0;
    while(k<MR_LONG && (g->played[i].path[k]=src[k]))k++;
    if(k==MR_LONG){g->played_overflow=1;return;}   /* no terminator: never a usable path */
    ST(&g->played[i].valid,gen);
}
/* Stock pad start 0x80018310 (after its pad check), on Main for every trigger:
 * pad buttons, MIDI and the Editor. Only starts during an open take count. */
KEEP void mr_play(uint32_t kind,uint32_t pad) {
    (void)kind;SD_NOTE(SD_PLAY);
    MasterRef *g=LD(&mr_state);
    if(!g || pad>=MR_PADS || !LD(&g->played_open))return;
    record_played(g,pad,LD(&g->played_gen));
}

/* ---- Recorder task ---- */
static int normal_recording(void) {
    static const uint8_t channels[]={0,1,2,4,6,8,10};
    if(B8(AT(0x801f5f00u,0x800e2f00u))!=255 || (W(AT(0x8077ce70u,0x8066a2d0u))&0x557u)!=0x557u)return 0;
    for(uint32_t i=0;i<7;i++)if(!W(AT(0x8077e87cu,0x8066bcdcu)+channels[i]*4u))return 0;
    return 1;
}
/* Stock recorder start, after all seven streams are registered (0x8000b158).
 * Pad-record takes (a pad record target) are not ordinary takes. */
KEEP void mr_admit(void) {
    SD_NOTE(SD_ADMIT);
    MasterRef *g=LD(&mr_state);if(!g)return;
    /* Any admission ends a take whose stop never reached the setter (card
     * cleanup finalizes without it). */
    ST(&g->stock_recording,0);ST(&g->played_open,0);
    if(!normal_recording() || interrupt()){ST(&g->stock_recording,0);return;}
    g->admit_revoked=LD(&g->revoked);
    /* A fresh played set, then open it, then add the pads already playing. */
    uint32_t gen=g->played_gen+1;if(!gen)gen=1;
    ST(&g->played_gen,gen);g->played_overflow=0;ST(&g->played_count,0);
    ST(&g->played_open,1);
    for(uint32_t p=0;p<MR_PADS;p++)if(ACTIVE(p))record_played(g,p,gen);
    ST(&g->stock_recording,1);
    ST(&g->admitted,g->admitted+1);
}
/* Stock stop cursor setter (0x80006918), inside RecStop before the stock
 * files are finalized. Only RecStop's call ends a take. */
KEEP void mr_stop(uint32_t selected,uint32_t caller) {
    (void)selected;SD_NOTE(SD_STOP);
    MasterRef *g=LD(&mr_state);if(!g)return;
    if(caller!=REC_STOP_RETURN)return;
    ST(&g->played_open,0);   /* first: later pad starts belong to no take */
    uint32_t open=LD(&g->stock_recording);
    ST(&g->stock_recording,0);
    if(!open)return;
    /* Build locally: stop_path changes only together with stopped. */
    uint16_t path[MR_PATH];uint32_t n=0;
    while(n<MR_DIR && TAKE_DIR[n]){path[n]=TAKE_DIR[n];n++;}
    path[n]=0;
    if(n>=MR_DIR || n<=sizeof(RECORDER)/2-1 || !prefix16(path,RECORDER) || !append(path,n,MASTER) ||
       LD(&g->revoked)!=g->admit_revoked){g->stop_faults++;return;}
    for(uint32_t i=0;i<MR_PATH;i++)g->stop_path[i]=path[i];
    g->stop_revoked=g->admit_revoked;
    uint32_t count=LD(&g->played_count),gen=g->played_gen,kept=0;
    g->stop_played_overflow=g->played_overflow || count>MR_PLAYED;
    for(uint32_t i=0;i<count && i<MR_PLAYED;i++)
        if(LD(&g->played[i].valid)==gen)g->stop_played[kept++]=g->played[i];
    g->stop_played_count=kept;
    ST(&g->stopped,g->stopped+1);
}

static int chain_on(void) {return CHAIN_MODE[0]==CHAIN_ON_A && CHAIN_MODE[1]==CHAIN_ON_B;}

/* ---- Main: assign the chain, as the Editor's select does ---- */
/* Final states are written only from POSTED and only for the posted serial;
 * a newer POSTED, LOST or SUPERSEDED is never overwritten. The serial is then
 * never handled again. Main does not block between the check and the swap. */
static void handoff_done(MasterRef *g,uint32_t serial,uint32_t state,uint32_t result) {
    uint32_t posted=MR_HANDOFF_POSTED;
    g->handled=serial;
    if(serial!=g->handoff_serial)return;
    g->handoff_result=result;
    __atomic_compare_exchange_n(&g->handoff_state,&posted,state,0,__ATOMIC_RELEASE,__ATOMIC_RELAXED);
}
/* A saved pad path the chain carries: a take master that fits our buffers. */
static int carried(uint16_t *dst,uint32_t pad) {
    const volatile uint16_t *src=CONFIG_PATH(pad);
    uint32_t n=0;
    while(n<MR_PATH && (dst[n]=src[n]))n++;
    if(n>=MR_PATH || !prefix16(dst,RECORDER))return 0;
    uint32_t tail=sizeof(MASTER)/2-1;
    return n>tail && same16(dst+n-tail,MASTER,tail+1);
}
static int saved_as(uint32_t pad,const uint16_t *path) {
    const volatile uint16_t *src=CONFIG_PATH(pad);
    for(uint32_t i=0;i<MR_PATH;i++){if(src[i]!=path[i])return 0;if(!path[i])return 1;}
    return 0;
}
/* Main task only (priority 13). The stock calls below can block on the card,
 * letting the worker run and supersede this serial meanwhile. */
static void handoff(MasterRef *g,uint32_t serial) {
    if((int32_t)(serial-g->handled)<=0)return;
    if(LD(&g->handoff_state)!=MR_HANDOFF_POSTED || serial!=g->handoff_serial)return;
    /* Revocation is incremented on Main only, so this comparison is exact. */
    if(LD(&g->revoked)!=g->handoff_revoked){handoff_done(g,serial,MR_HANDOFF_SKIPPED,5);return;}
    if(!chain_on()){handoff_done(g,serial,MR_HANDOFF_SKIPPED,6);return;}
    /* A new take or any RecPlayCtl callback: leave it posted for a repost. */
    if(LD(&g->stock_recording) || RECORDER_BUSY)return;
    /* An assignment still loading has not saved its path yet: wait for its
     * completion (Main clears the flag on success and on failure alike). */
    for(uint32_t p=0;p<MR_PADS;p++)if(PENDING(p))return;
    if((RECORD_TARGET()&255u)<MR_PADS){handoff_done(g,serial,MR_HANDOFF_SKIPPED,2);return;}
    /* Each pad's anchor entry stands in for its master: stock reload keeps
     * an assigned path only while the pad's folder lists this basename. The
     * chain covers the pads from pad 1 up to the first without an anchor. */
    int32_t index[MR_PADS];
    uint16_t anchor[sizeof(ANCHOR_PATH)/2];
    uint32_t pads=0;
    for(uint32_t i=0;i<sizeof(ANCHOR_PATH)/2;i++)anchor[i]=ANCHOR_PATH[i];
    for(;pads<MR_PADS;pads++) {
        anchor[ANCHOR_DIGIT]=(uint16_t)('1'+pads);
        if((index[pads]=LOOKUP(pads,ANCHOR))<0)break;
        if(!same16(PATH_OF(pads,index[pads]),anchor,sizeof(anchor)/2)){handoff_done(g,serial,MR_HANDOFF_FAILED,4|pads<<12);return;}
    }
    if(!pads){handoff_done(g,serial,MR_HANDOFF_FAILED,3);return;}
    /* The new chain: the new take, then the takes now saved on the chain pads
     * in order, skipping hand-picked or empty pads and repeats. Pads past its
     * end keep their sound; pads already holding their entry are skipped. */
    uint32_t length=1,mask=1;
    for(uint32_t i=0;i<MR_PATH;i++)g->next[0][i]=g->posted_path[i];
    for(uint32_t p=0;p<pads && length<pads;p++) {
        if(!carried(g->next[length],p))continue;
        uint32_t repeat=0;
        for(uint32_t q=0;q<length;q++)repeat|=same16(g->next[q],g->next[length],MR_PATH);
        if(!repeat)length++;
    }
    for(uint32_t p=1;p<length;p++)if(!saved_as(p,g->next[p]))mask|=1u<<p;
    /* Format is judged from each pad's anchor entry (48 kHz); of the path only
     * the extension is read. Every pad is checked before any is assigned. */
    for(uint32_t p=0;p<MR_PADS;p++) {
        if(!(mask>>p&1))continue;
        uint32_t format=VALIDATE(g->next[p],p,index[p]);
        if(format){handoff_done(g,serial,MR_HANDOFF_FAILED,0x100u|format|p<<12);return;}
    }
    for(uint32_t p=0;p<MR_PADS;p++)if((mask>>p&1) && PLAYING(p))STOP_PAD(p);
    if(LD(&g->handoff_state)!=MR_HANDOFF_POSTED || serial!=g->handoff_serial){g->handled=serial;return;}
    /* Queued oldest first: the assignments complete (and save) in order, so a
     * shift cut short repeats a take rather than losing one. The stock
     * assignment queues the path pointer: keep it until the next one. */
    for(uint32_t p=MR_PADS;p-->0;) {
        if(!(mask>>p&1))continue;
        for(uint32_t i=0;i<MR_PATH;i++)g->assigned[p][i]=g->next[p][i];
        ASSIGN(0,g->assigned[p],p,index[p],COUNT(p),1);
    }
    /* Queued, not yet loaded: the stock loader opens each master on its task. */
    g->chain_mask=mask;
    handoff_done(g,serial,MR_HANDOFF_ASSIGNED,0);
}

/* The card belongs to the recorder while any recording or playback runs
 * (pad recordings included) or a RecPlayCtl callback does: the worker makes
 * no file call then, and Main lists no anchor (RecPlayCtl rebuilds the pad
 * file lists when a pad recording finishes). The stock filesystem locks have
 * no priority inheritance, so a priority-1 holder could stall the recorder's
 * file work. */
/* The card is the recorder's: while it records, plays or finalizes, and on
 * v1.20 while Zoom's card test runs (a timing measurement on the recorder's
 * writer), the worker's file work waits. */
static int recorder_busy(const MasterRef *g) {return LD(&g->stock_recording) || REC_STATE || RECORDER_BUSY || CARD_TESTING();}
/* Main: the switches are refused while any recording runs or finalizes. */
KEEP int panel_recording(void) {return REC_STATE==1u || RECORDER_BUSY;}

/* ---- Main: the chain on/off switch (EFX + PAN hold, panel.c) ---- */
/* Off: takes stay off the pads (each still gets its history). Refused while
 * any recording runs or finalizes. EFX and PAN blink (on) or light steadily
 * (off) for 2 s. */
static void chain_toggle(MasterRef *g) {
    if(panel_recording()){mr_chain_refused++;return;}
    int to_on=!chain_on();
    CHAIN_MODE[0]=to_on?CHAIN_ON_A:0;CHAIN_MODE[1]=to_on?CHAIN_ON_B:0;
    SAVE();
    panel_show(SEL_EFX,SEL_PAN,(uint32_t)to_on);
    mr_chain_toggles++;
    if(to_on)__atomic_store_n(&g->anchor_pending,(1u<<MR_PADS)-1u,__ATOMIC_RELEASE);   /* check every pad folder */
}
/* Main: a pad folder gained the anchor: add it to that pad's file list (as
 * the stock post-record step does for a new pad recording) unless listed, so
 * the chain can use the pad without a rescan. While an assignment to the pad
 * loads or the recorder is busy, the worker asks again later. A post from
 * before the last storage change (stamp: the worker's count) is dropped: the
 * card may differ, and the worker checks every folder again. */
static void list_anchor(MasterRef *g,uint32_t pad,uint32_t stamp) {
    if(pad>=MR_PADS || stamp!=LD(&g->revoked))return;
    if(PENDING(pad) || recorder_busy(g)){__atomic_or_fetch(&g->anchor_relist,1u<<pad,__ATOMIC_ACQ_REL);return;}
    if(LOOKUP(pad,ANCHOR)>=0)return;
    if(!LIST_FILE(pad,ANCHOR,0))g->anchor_listed++;
}

/* ---- Main: five original receive calls ---- */
KEEP uint32_t mr_main_ready;   /* tick (never 0) when Main first returned from a receive */
KEEP uint32_t mr_main_waits;
KEEP int32_t mr_main_receive(uint32_t *packet) {
    SD_NOTE(SD_RECEIVE);
    __atomic_fetch_add(&mr_main_waits,1,__ATOMIC_RELEASE);   /* the previous packet is handled */
    int32_t result=RECEIVE(packet);
    if(!mr_main_ready)__atomic_store_n(&mr_main_ready,TICKS|1u,__ATOMIC_RELAXED);
    MasterRef *g=LD(&mr_state);if(!g)return result;
    if(packet[0]==MR_HANDOFF_EVENT && packet[1]==MR_HANDOFF_MAGIC)handoff(g,packet[2]);
    if(packet[0]==MR_HANDOFF_EVENT && packet[1]==MR_CHAIN_MAGIC)chain_toggle(g);
    if(packet[0]==MR_HANDOFF_EVENT && packet[1]==MR_ANCHOR_MAGIC)list_anchor(g,packet[2],packet[3]);
    if(packet[0]==MR_HANDOFF_EVENT && packet[1]==SA_TOGGLE_MAGIC && sa_toggle)sa_toggle();
#ifdef USB_MODE_SWITCH
    if(packet[0]==MR_HANDOFF_EVENT && packet[1]==USB_TOGGLE_MAGIC)usb_toggle();
#endif
    panel_restore();   /* ends a due switch LED show on any event */
    uint32_t storage=(packet[0]==0 && packet[2]>=0x32 && packet[2]<=0x35) ||
        (packet[0]==1 && packet[1]==0 && packet[2]<=5) ||
        (packet[0]==2 && (packet[2]==USB_STOP_EVENT || packet[2]==USB_START_EVENT));
    if(storage) {
        /* Paired with the worker: either it sees this revocation before its
         * next file call, or we see file_open and wait for its probe. */
        g->revoke_packet=packet[0]<<16|(packet[1]&255)<<8|(packet[2]&255);
        ST(&g->revoke_waits,LD(&mr_main_waits));   /* Main handles this packet (a mode change, mount) after we return */
        __atomic_fetch_add(&g->revoked,1,__ATOMIC_SEQ_CST);
        __atomic_thread_fence(__ATOMIC_SEQ_CST);
        if(!LD(&g->file_open))g->main_timed_out=0;
        else if(!g->main_timed_out) {
            for(uint32_t i=0;i<MR_WAIT_TICKS && LD(&g->file_open);i++)DELAY(1);
            g->main_timed_out=LD(&g->file_open);
        }
    }
    return result;
}

/* ---- Worker ---- */
static void post(MasterRef *g) {
    g->handoff_posts++;g->handoff_posted_at=g->polls;
    POST(MR_HANDOFF_EVENT,MR_HANDOFF_MAGIC,g->handoff_serial,0,0);
}
static int revoked(MasterRef *g) {return LD(&g->revoked)!=g->take_revoked;}
/* Clean and invalidate the buffer's lines: before a read so no dirty line can
 * later overwrite what DMA wrote, after it so stale lines are dropped. */
static void coherent(const void *p,uint32_t n) {
    uint32_t a=(uint32_t)p&~31u,end=((uint32_t)p+n+31u)&~31u;
    __asm__ volatile("dsb":::"memory");
    for(;a<end;a+=32)W(0xe000ef70u)=a;
    __asm__ volatile("dsb\n\tisb":::"memory");
}
/* Read-only probe. 1 exists (size in *bytes, first *got bytes in head when
 * head is given), 0 not found, -1 error. */
static int probe(const uint16_t *path,uint32_t *bytes,uint8_t *head,uint32_t *got) {
    uint32_t handle=0,info[4]={0};
    int32_t opened=OPEN(&handle,path,0,0x100);
    if(opened)return !handle && (uint32_t)opened==NOT_FOUND?0:-1;
    int ok=!INFO(handle,info);
    if(ok && head) {
        coherent(head,HEAD);
        ok=!READ(handle,head,HEAD,got) && *got<=HEAD;
        coherent(head,HEAD);
    }
    if(CLOSE(handle))ok=0;
    *bytes=info[0];return ok?1:-1;
}
static uint32_t u32(const uint8_t *p) {return p[0]|p[1]<<8|p[2]<<16|(uint32_t)p[3]<<24;}
static int is(const uint8_t *p,const char *t) {return p[0]==t[0] && p[1]==t[1] && p[2]==t[2] && p[3]==t[3];}
/* 48 kHz stereo PCM or float (the anchor's format, which the validator judges
 * for every take) whose data chunk ends exactly at the end of the file, as
 * stock postprocess writes it; a stale header fails the size match. A take
 * shorter than MIN_FRAMES (an accidental start and stop) is left out. */
static uint32_t playable(const uint8_t *h,uint32_t got,uint32_t bytes) {
    if(got<44 || !is(h,"RIFF") || !is(h+8,"WAVE"))return MR_FORMAT;
    uint32_t frame=0;
    for(uint32_t at=12;at+8<=got;) {
        uint32_t size=u32(h+at+4);
        if(size>bytes)return MR_FORMAT;
        if(is(h+at,"data")) {
            if(!frame || !size || at+8+size!=bytes)return MR_FORMAT;
            return size/frame<MIN_FRAMES?MR_SHORT:MR_OK;
        }
        if(is(h+at,"fmt ")) {
            if(size<16 || at+24>got)return MR_FORMAT;
            uint32_t tag=h[at+8]|h[at+9]<<8,channels=h[at+10]|h[at+11]<<8,align=h[at+20]|h[at+21]<<8;
            frame=(tag==1 || tag==3) && channels==2 && u32(h+at+12)==48000?align:0;
        }
        at+=8+size+(size&1);
    }
    return MR_FORMAT;
}
static uint32_t check(MasterRef *g) {
    __atomic_store_n(&g->file_open,1,__ATOMIC_SEQ_CST);
    __atomic_thread_fence(__ATOMIC_SEQ_CST);
    _Alignas(32) uint8_t head[HEAD];
    uint16_t split[MR_PATH];
    uint32_t n=0,bytes=0,got=0,ignored;
    while(g->path[n])n++;
    n-=sizeof(MASTER)/2-1;
    for(uint32_t i=0;i<n;i++)split[i]=g->path[i];
    int master=revoked(g)?-2:probe(g->path,&bytes,head,&got);
    int second=master!=1 || revoked(g) || !append(split,n,SPLIT)?-2:probe(split,&ignored,0,0);
    ST(&g->file_open,0);
    g->master_bytes=bytes;
    if(master==-2 || revoked(g))return MR_REVOKED;
    if(master<0)return MR_IO;
    if(!master)return MR_MISSING;
    if(second<0)return MR_IO;
    if(second)return MR_SPLIT;   /* pad 1 would play only the first part */
    return playable(head,got,bytes);
}
/* ---- Worker: HISTORY.TXT in the new take folder ----
 * "L6 HISTORY 2", one line per included recording folder (RECORDER/<take>)
 * or hand-picked sound (SOUND <path>), no repeats, newest first: the pad
 * files that played during the take (a take's folder, or a SOUND line), then
 * each played take's own history in turn. At most MR_ENTRIES lines: the rest
 * (the oldest) is left out and an OMITTED line says so; each listed take's
 * own HISTORY.TXT still lists what it included. TRUNCATED marks a list that
 * is incomplete (a history that could not be read or written, or 4 KiB
 * reached). Then "END <entries>". Folders are relative to the card root, '/'
 * separated. Version 1 files (oldest first, no limit) are read too, last
 * line first. */
static const char HEADER[]="L6 HISTORY 2\n";
#define HEADER_VERSION 11u      /* index of the version digit */
static const uint16_t HISTORY[]=u"\\HISTORY.TXT";
static const uint16_t HISTORY_TMP[]=u"\\HISTORY.TMP";
static uint32_t text(char *out,uint32_t at,const char *s) {
    while(*s && at<MR_HISTORY-1)out[at++]=*s++;
    return at;
}
/* Is line [start,end) of the history already present? */
static int listed(const MasterRef *g,uint32_t used,const char *line,uint32_t n) {
    for(uint32_t at=sizeof(HEADER)-1;at<used;) {
        uint32_t end=at;while(end<used && g->history[end]!='\n')end++;
        if(end-at==n) {
            uint32_t k=0;while(k<n && g->history[at+k]==line[k])k++;
            if(k==n)return 1;
        }
        at=end+1;
    }
    return 0;
}
/* Append one entry line (without its newline) unless present; room is kept
 * for "OMITTED\n", "TRUNCATED\n" and "END nnn\n". */
static uint32_t entry(MasterRef *g,uint32_t used,const char *line,uint32_t n) {
    if(!n || listed(g,used,line,n))return used;
    if(g->history_entries>=MR_ENTRIES){g->history_omitted=1;return used;}
    if(used+n+1>MR_HISTORY-32){g->history_truncated=1;return used;}
    for(uint32_t k=0;k<n;k++)g->history[used+k]=line[k];
    g->history[used+n]='\n';g->history_entries++;
    return used+n+1;
}
/* A card path (A:\...) as an entry: prefix, then the rest with '/' for '\'
 * and UTF-8 for non-ASCII. Returns the line length, 0 if it does not fit. */
static uint32_t card_line(char *line,uint32_t size,const char *prefix,const uint16_t *path,uint32_t units) {
    uint32_t n=0;
    while(*prefix && n<size)line[n++]=*prefix++;
    for(uint32_t i=3;i<units && path[i];i++) {
        uint32_t c=path[i]=='\\'?'/':path[i];
        if(c>=0xd800 && c<0xdc00 && i+1<units && path[i+1]>=0xdc00 && path[i+1]<0xe000)
            c=0x10000u+((c-0xd800u)<<10)+(path[++i]-0xdc00u);   /* a surrogate pair */
        if(c<0x80){if(n+1>size)return 0;line[n++]=(char)c;}
        else if(c<0x800){if(n+2>size)return 0;line[n++]=(char)(0xc0|c>>6);line[n++]=(char)(0x80|(c&63));}
        else if(c<0x10000){if(n+3>size)return 0;line[n++]=(char)(0xe0|c>>12);line[n++]=(char)(0x80|(c>>6&63));line[n++]=(char)(0x80|(c&63));}
        else {if(n+4>size)return 0;line[n++]=(char)(0xf0|c>>18);line[n++]=(char)(0x80|(c>>12&63));
              line[n++]=(char)(0x80|(c>>6&63));line[n++]=(char)(0x80|(c&63));}
    }
    return n;
}
/* File calls for the history (and the anchors): only while the recorder is
 * idle, and inside file_open so Main's storage-change wait covers them.
 * Returns 0 to make no call. A busy recorder sets history_defer even for an
 * anchor; history() clears it before use. */
static int io_begin(MasterRef *g) {
    if(recorder_busy(g)){g->history_defer=1;return 0;}
    __atomic_store_n(&g->file_open,1,__ATOMIC_SEQ_CST);
    __atomic_thread_fence(__ATOMIC_SEQ_CST);
    if(revoked(g)){ST(&g->file_open,0);return 0;}
    return 1;
}
static void io_end(MasterRef *g) {ST(&g->file_open,0);}
/* Read a played take's history into g->backing; its entry count, -1 if it
 * has none, -2 if it cannot be used (or no call was made). */
static int32_t read_backing(MasterRef *g,const uint16_t *file,uint32_t *bytes) {
    uint32_t handle=0,info[4]={0},got=0;
    if(!io_begin(g))return -2;
    int32_t opened=OPEN(&handle,file,0,0x100),ok=0;
    if(!opened) {
        ok=!INFO(handle,info) && info[0]<MR_HISTORY;
        if(ok) {
            coherent(g->backing,MR_HISTORY);
            ok=!READ(handle,g->backing,info[0],&got) && got==info[0];
            coherent(g->backing,MR_HISTORY);
        }
        if(CLOSE(handle))ok=0;
    }
    io_end(g);
    if(opened)return !handle && (uint32_t)opened==NOT_FOUND?-1:-2;
    if(!ok)return -2;
    const char *b=g->backing;
    if(got<sizeof(HEADER)-1+6 || b[got-1]!='\n')return -2;
    for(uint32_t k=0;k<sizeof(HEADER)-1;k++)if(k!=HEADER_VERSION && b[k]!=HEADER[k])return -2;
    if(b[HEADER_VERSION]!='1' && b[HEADER_VERSION]!='2')return -2;
    uint32_t last=got-1;while(last>0 && b[last-1]!='\n')last--;
    if(got-last<6 || b[last]!='E' || b[last+1]!='N' || b[last+2]!='D' || b[last+3]!=' ')return -2;
    uint32_t count=0;
    for(uint32_t k=last+4;k<got-1 && k<last+8;k++){if(b[k]<'0' || b[k]>'9')return -2;count=count*10+(uint32_t)(b[k]-'0');}
    if(got-1>last+8)return -2;
    *bytes=last;
    return (int32_t)count;
}
/* 1 if the file exists (read-only probe), 0 if not or no call was made. */
static int exists_file(MasterRef *g,const uint16_t *file) {
    uint32_t bytes;
    if(!io_begin(g))return 0;
    int found=probe(file,&bytes,0,0)!=0;   /* an error counts as present: say so */
    io_end(g);
    return found;
}
static int unwritten(const MasterRef *g,const uint16_t *folder,uint32_t n) {
    for(uint32_t i=0;i<MR_UNWRITTEN;i++)
        if(n<MR_DIR && !g->unwritten[i][n]) {
            uint32_t k=0;while(k<n && g->unwritten[i][k]==folder[k])k++;
            if(k==n)return 1;
        }
    return 0;
}
static int is_line(const char *line,uint32_t len,const char *text) {
    uint32_t k=0;while(k<len && text[k] && line[k]==text[k])k++;
    return k==len && !text[k];
}
/* Add a played take's own entries, if its history is complete. */
static uint32_t inherit(MasterRef *g,uint32_t used,const uint16_t *folder,uint32_t n) {
    uint16_t file[MR_PATH];
    if(n+sizeof(HISTORY_TMP)/2>MR_PATH){g->history_truncated=1;return used;}
    for(uint32_t i=0;i<n;i++)file[i]=folder[i];
    append(file,n,HISTORY);
    uint32_t end=0;int32_t count=read_backing(g,file,&end);
    if(count==-1) {
        /* No history: a take from before this firmware adds just its folder;
         * one whose history failed (remembered, or a temp file left) is
         * incomplete. */
        append(file,n,HISTORY_TMP);
        if(unwritten(g,folder,n) || exists_file(g,file))g->history_truncated=1;
        return used;
    }
    if(count<0){g->history_truncated=1;return used;}
    /* Version 2 lists newest first; version 1 oldest first, so its lines are
     * taken last to first to keep the new file newest first. */
    uint32_t entries=0,first=sizeof(HEADER)-1,v1=g->backing[HEADER_VERSION]=='1';
    for(uint32_t at=v1?end:first;v1?at>first:at<end;) {
        uint32_t start,stop;
        if(v1){stop=at-1;start=stop;while(start>first && g->backing[start-1]!='\n')start--;at=start;}
        else {start=at;stop=at;while(stop<end && g->backing[stop]!='\n')stop++;at=stop+1;}
        const char *line=g->backing+start;uint32_t len=stop-start;
        if(is_line(line,len,"TRUNCATED"))g->history_truncated=1;
        else if(is_line(line,len,"OMITTED"))g->history_omitted=1;
        else {used=entry(g,used,line,len);entries++;}
    }
    if(entries!=(uint32_t)count)g->history_truncated=1;
    return used;
}
static uint32_t write_file(MasterRef *g,const uint16_t *tmp,const uint16_t *final,uint32_t bytes) {
    uint32_t handle=0,got=0,status=MR_H_OK;
    if(!io_begin(g))return g->history_defer?MR_H_PENDING:MR_H_REVOKED;
    int32_t created=OPEN(&handle,tmp,0x501,0x80);
    if(created && !handle && (uint32_t)created==EXISTS && !revoked(g)) {
        (void)UNLINK(tmp);   /* left by an interrupted write */
        created=OPEN(&handle,tmp,0x501,0x80);
    }
    if(created)status=revoked(g)?MR_H_REVOKED:MR_H_CREATE;
    else {
        coherent(g->history,MR_HISTORY);   /* a 512-byte or larger write reads the buffer directly */
        int wrote=!revoked(g) && !WRITE(handle,g->history,bytes,&got) && got==bytes;
        int closed=!CLOSE(handle);
        /* After a storage change, make no further call on the new card. */
        if(revoked(g))status=MR_H_REVOKED;
        else if(!wrote || !closed){(void)UNLINK(tmp);status=wrote?MR_H_CLOSE:MR_H_WRITE;}
        else if(RENAME(tmp,final)){if(!revoked(g))(void)UNLINK(tmp);status=MR_H_RENAME;}
    }
    io_end(g);
    return status;
}
/* A played path that is a take master: the length of its folder, else 0. */
static uint32_t take_folder(const uint16_t *path,uint32_t n) {
    uint32_t tail=sizeof(MASTER)/2-1;
    return n<MR_PATH && n>tail && prefix16(path,RECORDER) && same16(path+n-tail,MASTER,tail+1)?n-tail:0;
}
/* Build and write the new take's history; MR_H_PENDING to retry later. */
static uint32_t history(MasterRef *g) {
    g->history_defer=0;
    if(recorder_busy(g))return MR_H_PENDING;
    if(revoked(g))return MR_H_REVOKED;
    g->history_entries=0;g->history_truncated=g->work_overflow;g->history_omitted=0;
    uint32_t used=text(g->history,0,HEADER);
    char line[MR_LONG*3+8];
    /* First the pad files that played (at most MR_PLAYED, so all fit). */
    for(uint32_t i=0;i<g->work_count;i++) {
        const uint16_t *path=g->work_played[i].path;
        uint32_t n=0;while(n<MR_LONG && path[n])n++;
        uint32_t folder=take_folder(path,n);
        uint32_t len=folder?card_line(line,sizeof(line),"",path,folder):card_line(line,sizeof(line),"SOUND ",path,n);
        if(len)used=entry(g,used,line,len);else g->history_truncated=1;
    }
    /* Then what each played take included, nearest first. */
    for(uint32_t i=0;i<g->work_count;i++) {
        const uint16_t *path=g->work_played[i].path;
        uint32_t n=0;while(n<MR_LONG && path[n])n++;
        uint32_t folder=take_folder(path,n);
        if(folder)used=inherit(g,used,path,folder);
    }
    if(g->history_defer)return MR_H_PENDING;   /* a take started: build it again later */
    if(revoked(g))return MR_H_REVOKED;
    if(g->history_omitted)used=text(g->history,used,"OMITTED\n");
    if(g->history_truncated)used=text(g->history,used,"TRUNCATED\n");
    char end[16];uint32_t e=0,v=g->history_entries,digits=1;
    for(uint32_t d=v;d>=10;d/=10)digits*=10;
    end[e++]='E';end[e++]='N';end[e++]='D';end[e++]=' ';
    for(;digits;digits/=10)end[e++]=(char)('0'+v/digits%10);
    end[e++]='\n';end[e]=0;
    used=text(g->history,used,end);
    /* The new take's folder: its master path without \MASTER.WAV. */
    uint16_t tmp[MR_PATH],final[MR_PATH];
    uint32_t n=0;while(g->path[n])n++;
    n-=sizeof(MASTER)/2-1;
    for(uint32_t i=0;i<n;i++)tmp[i]=final[i]=g->path[i];
    if(!append(tmp,n,HISTORY_TMP) || !append(final,n,HISTORY))return MR_H_NAME;
    return write_file(g,tmp,final,used);
}
/* After a final history result for the current take. */
static void history_done(MasterRef *g,uint32_t status) {
    g->history_pending=0;g->history_status=status;
    if(!status){g->history_written++;return;}
    g->history_failed++;
    /* Remember the folder, so later takes that include it say TRUNCATED. */
    uint16_t *slot=g->unwritten[g->unwritten_next++%MR_UNWRITTEN];
    uint32_t n=0;while(g->path[n])n++;
    n-=sizeof(MASTER)/2-1;
    for(uint32_t i=0;i<n && i<MR_DIR-1;i++)slot[i]=g->path[i];
    slot[n<MR_DIR-1?n:MR_DIR-1]=0;
}
/* ---- Worker: the pad folders' anchor files ----
 * Stock reload keeps a pad's path only while the pad's folder lists a file of
 * the same name, so each pad the chain uses needs A:\SOUND_PAD\PADn\MASTER.WAV.
 * While the chain is on (once after start-up, whenever it is switched on,
 * and after each storage change), each folder without one gets it: the same
 * 0.1 s silent 48 kHz stereo float file as the installers' anchor, written as
 * MASTER.TMP and renamed (an existing MASTER.WAV, ours or not, is never
 * replaced). Main then lists it. A failed folder (no card, say) waits for the
 * next storage change. */
enum {MR_A_OK=0,MR_A_EXISTED=1,MR_A_CREATE=2,MR_A_WRITE=3,MR_A_CLOSE=4,MR_A_RENAME=5,MR_A_PROBE=6,MR_A_DEFER=7};
#define ANCHOR_HEADER 512u
#define ANCHOR_BYTES (ANCHOR_HEADER+4800u*8u)   /* 38,912 */
#define ANCHOR_SETTLE 2000u           /* ms without a storage change before a check */
/* CONFIG+0x2340: File Transfer Mode (the card is the computer's). Set by the
 * mode change 0x8000c220 on Main and cleared by 0x8000c288 after the remount;
 * stock card code reads it (0x80006290) before using the card. */
#define TRANSFER_MODE W(CONFIG+0x2340u)
/* The anchor's 512-byte header: RIFF/WAVE, fmt (IEEE float, 2 ch, 48 kHz,
 * 32-bit), a JUNK chunk to 504, then data. */
static void anchor_header(uint8_t *h) {
    static const uint8_t head[44]={'R','I','F','F',0xf8,0x97,0,0, 'W','A','V','E','f','m','t',' ',16,0,0,0,3,0,2,0,
        0x80,0xbb,0,0, 0x00,0xdc,0x05,0, 8,0,32,0, 'J','U','N','K',0xcc,0x01,0,0};
    for(uint32_t i=0;i<ANCHOR_HEADER;i++)h[i]=i<44?head[i]:0;
    h[504]='d';h[505]='a';h[506]='t';h[507]='a';h[508]=0x00;h[509]=0x96;h[510]=0;h[511]=0;
}
static uint32_t make_anchor(MasterRef *g,uint32_t pad) {
    uint16_t final[sizeof(ANCHOR_PATH)/2],tmp[sizeof(ANCHOR_TMP)/2];
    for(uint32_t i=0;i<sizeof(final)/2;i++)final[i]=ANCHOR_PATH[i];
    for(uint32_t i=0;i<sizeof(tmp)/2;i++)tmp[i]=ANCHOR_TMP[i];
    final[ANCHOR_DIGIT]=tmp[ANCHOR_DIGIT]=(uint16_t)('1'+pad);
    /* Storage changes count from the one anchors() last saw: take_revoked is
     * free (no take is being checked or given a history) and the next take
     * sets it again. */
    g->take_revoked=g->anchor_revoked;
    if(!io_begin(g))return MR_A_DEFER;
    uint32_t bytes,handle=0,got=0,status=MR_A_OK;
    int found=probe(final,&bytes,0,0);
    if(found){io_end(g);return found>0?MR_A_EXISTED:MR_A_PROBE;}
    int32_t created=OPEN(&handle,tmp,0x501,0x80);
    if(created && !handle && (uint32_t)created==EXISTS && !revoked(g)) {
        (void)UNLINK(tmp);created=OPEN(&handle,tmp,0x501,0x80);   /* left by an interrupted write */
    }
    if(created)status=MR_A_CREATE;
    else {
        /* The history buffer is free here (no history pending): the header,
         * then zeros, in 4 KiB writes. */
        char *buf=g->history;int wrote=1,busy=0;
        anchor_header((uint8_t *)buf);
        for(uint32_t i=ANCHOR_HEADER;i<MR_HISTORY;i++)buf[i]=0;
        for(uint32_t done=0;wrote && done<ANCHOR_BYTES;) {
            uint32_t n=ANCHOR_BYTES-done<MR_HISTORY?ANCHOR_BYTES-done:MR_HISTORY;
            coherent(buf,MR_HISTORY);
            busy=recorder_busy(g);   /* a recording starts: stop, and finish later */
            wrote=!busy && !revoked(g) && !WRITE(handle,buf,n,&got) && got==n;
            if(!done)for(uint32_t i=0;i<ANCHOR_HEADER;i++)buf[i]=0;   /* later writes are all zeros */
            done+=n;
        }
        int closed=!CLOSE(handle);   /* even if busy: the handle must not stay open */
        if(busy || revoked(g))status=MR_A_DEFER;   /* the temp file is replaced next time */
        else if(!wrote || !closed){(void)UNLINK(tmp);status=wrote?MR_A_CLOSE:MR_A_WRITE;}
        else if(RENAME(tmp,final)){if(!revoked(g))(void)UNLINK(tmp);status=MR_A_RENAME;}
    }
    io_end(g);
    return status;
}
/* One pad folder per step, while the recorder is idle and no take is being
 * handled, and only on a settled card: Main has handled the last storage
 * change (a File Transfer Mode change or mount runs on Main), 2 s have passed
 * since it and the card is not in File Transfer Mode. A deferred folder is
 * tried again. */
static void anchors(MasterRef *g) {
    uint32_t all=(1u<<MR_PADS)-1u,now=TICKS,revoked_now=LD(&g->revoked);
    if(revoked_now!=g->anchor_revoked) {
        /* A new card, or the same one changed: check every folder again (off,
         * switching the chain on does); posts for the old card are void. */
        g->anchor_revoked=revoked_now;g->anchor_quiet_from=now;ST(&g->anchor_relist,0);g->anchor_relists=0;
        if(chain_on())__atomic_or_fetch(&g->anchor_pending,all,__ATOMIC_ACQ_REL);
    }
    if(!g->anchor_boot && chain_on() && LD(&mr_main_ready)) {
        g->anchor_boot=1;__atomic_or_fetch(&g->anchor_pending,all,__ATOMIC_ACQ_REL);
    }
    uint32_t relist=LD(&g->anchor_relist);
    if(relist && !recorder_busy(g) && g->polls-g->anchor_relist_at>=RETRY_POLLS) {
        uint32_t pad=(uint32_t)__builtin_ctz(relist);
        __atomic_and_fetch(&g->anchor_relist,~(1u<<pad),__ATOMIC_ACQ_REL);
        if(g->anchor_relists<POSTS) {   /* bounded per card: a pad whose load never completes */
            g->anchor_relists++;g->anchor_relist_at=g->polls;POST(MR_HANDOFF_EVENT,MR_ANCHOR_MAGIC,pad,g->anchor_revoked,0);
        }
    }
    uint32_t pending=LD(&g->anchor_pending);
    if(!pending || !chain_on() || g->pending || g->history_pending || recorder_busy(g))return;
    if(TRANSFER_MODE || LD(&mr_main_waits)==LD(&g->revoke_waits) || now-g->anchor_quiet_from<ANCHOR_SETTLE)return;
    uint32_t pad=(uint32_t)__builtin_ctz(pending),status=make_anchor(g,pad);
    g->anchor_status=status;
    if(status==MR_A_DEFER)return;
    __atomic_and_fetch(&g->anchor_pending,~(1u<<pad),__ATOMIC_ACQ_REL);
    if(status==MR_A_EXISTED)g->anchor_existed++;
    else if(status==MR_A_OK){g->anchor_created++;POST(MR_HANDOFF_EVENT,MR_ANCHOR_MAGIC,pad,g->anchor_revoked,0);}
    else g->anchor_failed++;
}
KEEP uint32_t mr_worker_step(void) {
    MasterRef *g=LD(&mr_state);if(!g)return 0;
    g->polls++;
    panel_poll();   /* the EFX + PAN and AUX 1 + AUX 2 holds */
    uint32_t s=LD(&g->stopped);
    /* A take's history is finished before the next take is taken in. */
    if(s!=g->seen && !g->history_pending) {
        /* Copy, then confirm no newer stop overwrote the path meanwhile. */
        for(uint32_t i=0;i<MR_PATH;i++)g->path[i]=g->stop_path[i];
        g->work_count=g->stop_played_count;g->work_overflow=g->stop_played_overflow;
        for(uint32_t i=0;i<g->work_count;i++)g->work_played[i]=g->stop_played[i];
        __atomic_thread_fence(__ATOMIC_ACQUIRE);
        if(LD(&g->stopped)!=s)return 10;
        g->seen=s;g->pending=1;g->take_revoked=g->stop_revoked;
        /* A newer take replaces one Main has not handled yet. */
        uint32_t posted=MR_HANDOFF_POSTED;
        __atomic_compare_exchange_n(&g->handoff_state,&posted,MR_HANDOFF_SUPERSEDED,0,__ATOMIC_RELEASE,__ATOMIC_RELAXED);
    }
    if(g->pending) {
        /* Our stop ran inside a RecStop callback; once RecPlayCtl is idle
         * that callback has finalized every file. The check waits while the
         * recorder records or plays. */
        if(recorder_busy(g))return 10;
        g->pending=0;g->checked++;
        uint32_t status=check(g);
        g->last_status=status;
        if(status)g->refused++;
        else {
            for(uint32_t i=0;i<MR_PATH;i++)g->posted_path[i]=g->path[i];
            g->handoff_serial++;g->handoff_posts=0;g->handoff_revoked=g->take_revoked;
            ST(&g->handoff_state,MR_HANDOFF_POSTED);post(g);
        }
        /* Every take whose folder holds its master gets a history file. */
        if(status==MR_OK || status==MR_SHORT || status==MR_SPLIT || status==MR_FORMAT) {
            g->history_pending=1;g->history_status=MR_H_PENDING;
        }
    }
    if(g->history_pending) {
        uint32_t status=history(g);
        if(status!=MR_H_PENDING)history_done(g,status);
    }
    anchors(g);
    /* Repost a handoff Main has not handled (its queue may have been full). */
    if(LD(&g->handoff_state)==MR_HANDOFF_POSTED && g->polls-g->handoff_posted_at>=RETRY_POLLS) {
        uint32_t posted=MR_HANDOFF_POSTED;
        if(g->handoff_posts<POSTS)post(g); /* Main ignores handled serials */
        else __atomic_compare_exchange_n(&g->handoff_state,&posted,MR_HANDOFF_LOST,0,__ATOMIC_RELEASE,__ATOMIC_RELAXED);
    }
    return 0;
}
#ifdef MR_STACK_PAINT
/* Trial builds measure the worker stack: paint 7 KiB below the entry frame of
 * the 8-KiB stack once; the status query finds the deepest overwritten word. */
KEEP uint32_t *mr_stack_low,*mr_stack_high;
#endif
KEEP __attribute__((noreturn)) void mr_worker_entry(void *unused) {
    (void)unused;
#ifdef MR_STACK_PAINT
    uint32_t sp;__asm__ volatile("mov %0, sp":"=r"(sp));
    uint32_t *high=(uint32_t*)((sp-128u)&~3u),*low=(uint32_t*)((sp-7u*1024u)&~3u);
    for(volatile uint32_t *p=low;p<high;p++)*p=MR_STACK_PAINT;
    mr_stack_low=low;ST(&mr_stack_high,high);
#endif
    for(;;)DELAY(mr_worker_step()==10?10u:25u);
}

/* ---- Startup: two original startup sites ---- */
#define WORKER_WORDS 2048u
#define WORKER_PRIORITY 1u      /* below every stock task: nothing here is timed */
KEEP void startup_observe(uint32_t unused,uint32_t first_result) {
    (void)unused;
    if(!mr_startup_status)mr_startup_status=first_result?2:1;
}
/* After stock idle-task creation. One attempt; state and worker stay until
 * reboot. Hooks do nothing until the state is published, after the worker. */
KEEP void startup_register(void) {
    if(mr_startup_status!=1)return;
    mr_startup_status=3;
    /* 32-byte aligned, so the buffers' cache lines are ours alone. */
    uint8_t *raw=ALLOC(sizeof(MasterRef)+31u);if(!raw)return;
    MasterRef *g=(MasterRef*)(((uint32_t)raw+31u)&~31u);
    for(uint32_t i=0;i<sizeof(*g);i++)((uint8_t*)g)[i]=0;
    if(CREATE(mr_worker_entry,"L6PadRef",WORKER_WORDS,0,WORKER_PRIORITY,&g->task)!=1 || !g->task)return;
    ST(&mr_state,g);mr_startup_status=4;
}
