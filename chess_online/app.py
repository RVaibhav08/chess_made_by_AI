"""Flask server exposing the chess API."""

import os, uuid, time
from flask import Flask, render_template, request, jsonify, session

from chess_engine import (initial_board, generate_legal_moves, in_check, make_move)
from chess_learning import LearningDB, learn_from_game
from ai import find_best_move

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-change-me')
DB = LearningDB()
AI_DEPTH = int(os.environ.get('AI_DEPTH', '3'))

SESSIONS = {}
SESSION_TTL = 3600

def get_sid():
    if 'sid' not in session:
        session['sid'] = str(uuid.uuid4())
    return session['sid']

def prune_sessions():
    now = time.time()
    stale = [k for k, v in SESSIONS.items() if now - v['_created'] > SESSION_TTL]
    for k in stale:
        del SESSIONS[k]

def new_game_state():
    return {
        'board': initial_board(),
        'castling_rights': {'wK': True, 'wQ': True, 'bK': True, 'bQ': True},
        'en_passant_target': None,
        'turn': 'w',
        'moves_played': [],
        'boards_before': [],
        'ai_color': 'b',
        'game_over': False,
        'result': None,
        'last_move': None,
        '_created': time.time(),
    }

def serialize(game, ai_move_info=None):
    legal = [] if game['game_over'] else generate_legal_moves(
        game['board'], game['turn'], game['castling_rights'], game['en_passant_target'])
    legal_dicts = [{'from': [m[0], m[1]], 'to': [m[2], m[3]], 'promotion': m[4]} for m in legal]
    check = in_check(game['board'], game['turn'])
    if game['game_over']:
        msg = {'w': "Checkmate! You win!", 'b': "Checkmate! AI wins!",
               'draw': "Stalemate - draw."}.get(game['result'], "Game over")
    elif check:
        msg = "You're in check!" if game['turn'] == 'w' else "AI is in check."
    else:
        msg = "Your turn" if game['turn'] == 'w' else "AI's turn"
    return {
        'board': game['board'],
        'turn': game['turn'],
        'legal_moves': legal_dicts,
        'game_over': game['game_over'],
        'result': game['result'],
        'status_message': msg,
        'check': check,
        'last_move': game['last_move'],
        'ai_move': ai_move_info,
    }

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/new_game', methods=['POST'])
def api_new_game():
    prune_sessions()
    sid = get_sid()
    game = new_game_state()
    SESSIONS[sid] = game
    return jsonify(serialize(game))

@app.route('/api/move', methods=['POST'])
def api_move():
    sid = get_sid()
    game = SESSIONS.get(sid)
    if not game:
        return jsonify({'error': 'No active game. Start a new one.'}), 400
    if game['game_over']:
        return jsonify({'error': 'Game is over. Start a new one.'}), 400

    data = request.get_json(silent=True) or {}
    try:
        fr = int(data['from'][0]); fc = int(data['from'][1])
        tr = int(data['to'][0]);   tc = int(data['to'][1])
    except (KeyError, TypeError, ValueError, IndexError):
        return jsonify({'error': 'Invalid move payload'}), 400

    legal = generate_legal_moves(game['board'], game['turn'],
                                 game['castling_rights'], game['en_passant_target'])
    matching = None
    for m in legal:
        if m[0] == fr and m[1] == fc and m[2] == tr and m[3] == tc:
            matching = m
            if matching[4] is None and game['board'][fr][fc] and \
               game['board'][fr][fc][1] == 'P' and tr in (0, 7):
                matching = (fr, fc, tr, tc, 'Q', matching[5], matching[6])
            break
    if matching is None:
        return jsonify({'error': 'Illegal move'}), 400

    game['boards_before'].append([row[:] for row in game['board']])
    game['moves_played'].append(matching)
    ncr, nep = make_move(game['board'], matching, game['castling_rights'], game['en_passant_target'])
    game['castling_rights'] = ncr
    game['en_passant_target'] = nep
    game['turn'] = 'b'
    game['last_move'] = {'from': [fr, fc], 'to': [tr, tc]}

    ai_legal = generate_legal_moves(game['board'], 'b', game['castling_rights'], game['en_passant_target'])
    if not ai_legal:
        game['game_over'] = True
        game['result'] = 'w' if in_check(game['board'], 'b') else 'draw'
        learn_from_game(DB, game['moves_played'], game['boards_before'], 'b', game['result'])
        return jsonify(serialize(game))

    try:
        ai_move, source = find_best_move(game['board'], 'b', game['castling_rights'],
                                         game['en_passant_target'], DB,
                                         move_count=len(game['moves_played']),
                                         depth=AI_DEPTH)
    except Exception as e:
        return jsonify({'error': 'AI search failed: ' + str(e)}), 500
    if ai_move is None:
        game['game_over'] = True
        game['result'] = 'w'
        learn_from_game(DB, game['moves_played'], game['boards_before'], 'b', 'w')
        return jsonify(serialize(game))

    game['boards_before'].append([row[:] for row in game['board']])
    game['moves_played'].append(ai_move)
    ncr, nep = make_move(game['board'], ai_move, game['castling_rights'], game['en_passant_target'])
    game['castling_rights'] = ncr
    game['en_passant_target'] = nep
    game['turn'] = 'w'
    game['last_move'] = {'from': [ai_move[0], ai_move[1]], 'to': [ai_move[2], ai_move[3]]}

    human_legal = generate_legal_moves(game['board'], 'w', game['castling_rights'], game['en_passant_target'])
    if not human_legal:
        game['game_over'] = True
        game['result'] = 'b' if in_check(game['board'], 'w') else 'draw'
        learn_from_game(DB, game['moves_played'], game['boards_before'], 'b', game['result'])

    return jsonify(serialize(game, ai_move_info={
        'from': [ai_move[0], ai_move[1]],
        'to': [ai_move[2], ai_move[3]],
        'source': source,
    }))

@app.route('/api/stats', methods=['GET'])
def api_stats():
    return jsonify(DB.get_stats())

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)