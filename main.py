# Runs at power-up / RESET: starts the game named here (a module copied to the board's root).
GAME = "gap_glider"

import screen          # first: the frame buffer needs a big free block before the game is compiled

__import__(GAME).main()
