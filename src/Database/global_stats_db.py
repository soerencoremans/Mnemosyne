import time

in_game_time = 0
start_game_time = 0


def start_game(in_game_time_param):
    global in_game_time
    global start_game_time
    in_game_time = in_game_time_param
    start_game_time = time.time()


def get_game_time():
    global in_game_time
    global start_game_time
    return in_game_time + time.time() - start_game_time
