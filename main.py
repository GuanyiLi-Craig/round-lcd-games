# Runs at power-up / RESET: starts the game named here (a module copied to the board's root).
GAME = "gap_glider"

import screen          # first: the frame buffer needs a big free block before the game is compiled

try:
    __import__(GAME).main()
except Exception as e:  # not KeyboardInterrupt, so tools/pyb.py can still stop the game
    # Keep the error (error_log.txt on the board), show it, and start again.
    import sys, time, machine
    sys.print_exception(e)
    with open("error_log.txt", "a") as f:
        sys.print_exception(e, f)
    screen.fb.fill(0)
    for i, s in enumerate(("GAME ERROR", type(e).__name__, "see error_log.txt", "restarting...")):
        screen.fb.text(s, 120 - len(s) * 4, 92 + 14 * i, 0xFFFF)
    screen.lcd.show(screen.buf)
    time.sleep(4)
    machine.reset()
