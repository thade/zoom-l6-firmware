/* The stock firmware these sources are built for: Zoom's L6 v1.10 or v1.20,
 * chosen with -DL6_STOCK=110 or -DL6_STOCK=120 (tools/firmware/stock_target.py).
 * AT(v110, v120) is the stock address or value for that version. The two
 * columns are the reviewed map in tools/firmware/stock_v120_map.json and
 * stock_target.MANUAL. Shared by the C sources and master_hooks.S. */
#ifndef L6_STOCK_TARGET_H
#define L6_STOCK_TARGET_H
#if L6_STOCK==110
#define AT(v110,v120) (v110)
#elif L6_STOCK==120
#define AT(v110,v120) (v120)
#else
#error "build with -DL6_STOCK=110 or -DL6_STOCK=120"
#endif
#endif
