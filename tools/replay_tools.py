from data.mock_data import replays


def get_replay(trade_id):
    return replays.get(trade_id, [])
