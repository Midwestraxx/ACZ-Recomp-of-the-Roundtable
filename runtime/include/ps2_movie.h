/* AC Zero: larger replacement pictures for the game's movies.  See
 * ps2_movie.c. */
#ifndef PS2_MOVIE_H
#define PS2_MOVIE_H

#include "ps2_runtime.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Which 16-pixel strip of which picture a sprite shows, in one word; 0 means
 * it is no movie.  Written into the unused value of the TEXFLUSH the game
 * sends before each strip, below PS2_MOVIE_MARK. */
#define PS2_MOVIE_MARK          0x4D4F5649u
#define PS2_MOVIE_TAG(m, p, s)  (0x80000000u | ((u32)(s) << 22) | ((u32)(m) << 16) | (u32)(p))
#define PS2_MOVIE_PICTURE(t)    ((t) & 0xFFFFu)
#define PS2_MOVIE_NUMBER(t)     (((t) >> 16) & 63u)
#define PS2_MOVIE_STRIP(t)      (((t) >> 22) & 63u)
#define PS2_MOVIE_FRAME(t)      ((t) & 0x803FFFFFu)     /* without the strip */

void ps2_movie_attach(void);              /* ps2_movie_hook.c */

/* The game starts a movie: 1 if there is a replacement to show. */
int  ps2_movie_begin(u32 number);
/* The game is at this picture. */
void ps2_movie_at(u32 tag);

/* Renderer: borrows the decoded picture for a tag, or returns NULL if there is
 * none (the game's own is drawn).  *got is the tag of the picture handed out,
 * which is an earlier one if the decoder is late.  Give it back soon. */
const u8 *ps2_movie_borrow(u32 tag, u32 *w, u32 *h, u32 *got);
void ps2_movie_return(void);

#ifdef __cplusplus
}
#endif
#endif
