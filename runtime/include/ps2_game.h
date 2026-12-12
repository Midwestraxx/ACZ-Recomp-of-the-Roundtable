/* ps2_game.h -- the game this runtime is built for: Ace Combat Zero (US).
 *
 * The runtime started as sal063's Ace Combat 5 recompilation; this branch
 * builds Ace Combat Zero only.  Values tied to the executable live here.
 */
#ifndef PS2_GAME_H
#define PS2_GAME_H

#define PS2_GAME_ID            "SLUS-21346"
#define PS2_GAME_ELF           "SLUS_213.46"
#define PS2_GAME_NAME          "Ace Combat Zero"
#define PS2_GAME_TITLE         "Ace Combat Zero - The Belkan War"
#define PS2_GAME_SETTINGS_FILE "aczero_settings.ini"
#define PS2_GAME_PIPELINE_FILE "aczero_pipelines"
#define PS2_GAME_SAVE_DIR      "saves-aczero"
/* A radio archive on the disc, for file self-tests. */
#define PS2_GAME_RADIO_ARCHIVE "cd:\\STREAM\\RADIOUSA.PAC"

/* End of .text; data patches below this are refused. */
#define PS2_GAME_CODE_END      0x00389720u
/* The EE sound library's count of SPU transfers issued (NUSNDSTR). */
#define PS2_GAME_NUSNDSTR_SEQ  0x004233ECu
/* libdbc 3.02 accepts only a dbcman.irx version of 0x031x. */
#define PS2_GAME_DBC_VERSION   0x0310u

/* The AC5/AC Zero build switch is gone; any leftover use is an error. */
#pragma GCC poison PS2_GAME_AC5 PS2_GAME_ACZERO

#endif
