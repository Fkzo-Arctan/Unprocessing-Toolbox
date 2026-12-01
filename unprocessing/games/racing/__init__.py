def create_game(context):
    from .game import create_game as create_racing

    return create_racing(context)
