/* AC Zero: follows the game's movie player for ps2_movie.c.
 *
 * The game: 00297438(player) starts the movie numbered at player + 0x4E8.
 * 00295E38(player + 0x480, packet) decodes one picture with sceMpegGetPicture
 * and writes GS packets that draw it as 16-pixel-wide strips; it returns the
 * end of the packets.  The decoder's own picture count is at *(gp - 0x1D44) + 8;
 * it starts again at 0 with each piece of the file (about 1.5 MB), so changes
 * in it are counted here.
 * Each strip has a TEXFLUSH after its PRIM; the GS ignores its value, so the movie,
 * picture and strip number are put there and reach the renderer with the
 * draw they belong to, however late that is.  The game never writes that value
 * itself, so a movie without a replacement has the old ones cleared. */
#include "ps2_movie.h"
#include "ps2_game.h"
#include "ps2_hook.h"

#define MOVIE_START    0x00297438u
#define MOVIE_PICTURE  0x00295E38u
#define PLAYER_NUMBER  0x4E8u
#define GP_MPEG        0x1D44u
#define MPEG_COUNT     0x8u
#define GS_PRIM        0x00u
#define GS_TEXFLUSH    0x3Fu
#define STRIP_PRIM     0x156u          /* a textured, blended sprite with UV */

static u32 playing;              /* tag of the movie's first picture, or 0 */
static u32 packet_start;
static u32 pictures;             /* decoded since the movie started */
static u32 last_count;

static int before_start(ps2_ctx *ctx, void *user) {
    (void)user;
    u32 number = ps2_r32(ctx->r[4].uw[0] + PLAYER_NUMBER);
    pictures = 0;
    last_count = ~0u;
    playing = ps2_movie_begin(number) ? PS2_MOVIE_TAG(number, 0, 0) : 0;
    ps2_log("movie: %u starts, %s", number,
            playing ? "with a replacement picture" : "the game's own picture");
    return 0;
}

static int before_picture(ps2_ctx *ctx, void *user) {
    (void)user;
    packet_start = ctx->r[5].uw[0];
    return 0;
}

static int after_picture(ps2_ctx *ctx, void *user) {
    (void)user;
    u32 end = ctx->r[2].uw[0], strip = 0;
    u32 mpeg = ps2_r32(ctx->r[28].uw[0] - GP_MPEG);
    if (!mpeg || end <= packet_start || end - packet_start > 0x10000u) return 0;
    u32 count = ps2_r32(mpeg + MPEG_COUNT);
    if (count != last_count) pictures++;
    last_count = count;
    int replace = playing && pictures && pictures <= 0xFFFFu;
    u32 tag = playing + pictures - 1u;
    for (u32 a = packet_start + 16u; a + 16u <= end; a += 16u) {
        if (ps2_r32(a + 8u) != GS_TEXFLUSH || ps2_r32(a - 16u) != STRIP_PRIM
            || ps2_r32(a - 8u) != GS_PRIM)
            continue;
        ps2_w32(a, replace ? tag | (strip++ << 22) : 0u);
        ps2_w32(a + 4u, replace ? PS2_MOVIE_MARK : 0u);
    }
    if (!replace) return 0;
    ps2_movie_at(tag);
    if (PS2_DEVENV("PS2_MOVIE_LOG"))
        ps2_log("movie: picture %u, %u strips", pictures - 1u, strip);
    return 0;
}

void ps2_movie_attach(void) {
    if (ps2_hook_init() != 0
        || ps2_hook_before(MOVIE_START, before_start, NULL, 0, "movie") < 0
        || ps2_hook_before(MOVIE_PICTURE, before_picture, NULL, 0, "movie") < 0
        || ps2_hook_after(MOVIE_PICTURE, after_picture, NULL, 0, "movie") < 0)
        ps2_log("movie: not available (PS2_HOOK_ENTRIES=ON is needed)");
}
