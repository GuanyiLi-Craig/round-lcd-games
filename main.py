# Runs at power-up / RESET: starts the game named here (a module copied to the board's root).
GAME = "gap_glider"

__import__(GAME).main()
