#!/usr/bin/env python3
"""Send MIDI Start, clock at 120 BPM for a number of seconds, then Stop, to
the L6's USB MIDI I/O port. Used to check that MIDI clock starting and
stopping during a take does not count as a card change (experiment 44).
Sends nothing else. macOS only (CoreMIDI).

  l6_midi_clock.py [seconds]      default 8
"""
import ctypes as C,sys,time
import l6_midi_probe as m

ENDPOINT='L6 MIDI I/O Port'

def main():
    seconds=float(sys.argv[1]) if len(sys.argv)>1 else 8.0
    dest=[d for d in m.endpoints('Destination') if d['display_name']==ENDPOINT]
    if len(dest)!=1:sys.exit(f'{ENDPOINT} not found: is the L6 connected by USB?')
    client=m.REF();out=m.REF()
    title=m.cfstr(None,b'L6 clock check',0x08000100)
    try:m.check(m.client_new(title,None,None,C.byref(client)));m.check(m.out_new(client,title,C.byref(out)))
    finally:m.release(title)
    def send(data):
        storage=C.create_string_buffer(256);raw=C.create_string_buffer(bytes(data))
        first=m.packet_init(storage)
        if not m.packet_add(storage,len(storage),first,0,len(data),raw):raise RuntimeError('MIDI packet construction failed')
        m.check(m.send(out,dest[0]['ref'],storage))
    tick=60/120/24   # 24 clocks per quarter note at 120 BPM
    send([0xfa]);start=time.monotonic();n=0
    try:
        while time.monotonic()-start<seconds:
            send([0xf8]);n+=1
            time.sleep(max(0,start+n*tick-time.monotonic()))
    finally:send([0xfc])
    print(f'sent Start, {n} clocks over {time.monotonic()-start:.1f} s, Stop')
    m.client_free(client)
if __name__=='__main__':main()
