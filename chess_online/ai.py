"""Minimax with alpha-beta, powered by learned data."""

import math
from chess_engine import generate_legal_moves, in_check, make_move
from chess_learning import PIECE_VALUES

def evaluate(board, color, pst_adj, aggression=1.0):
    score = 0
    for r in range(8):
        for c in range(8):
            p = board[r][c]
            if p is None: continue
            val = PIECE_VALUES[p[1]]
            if p[1] in ('N','B','R','Q'):
                val = int(val * aggression)
            adj = pst_adj.get((p[1], p[0], r, c), 0)
            score += (val + adj) if p[0] == color else -(val + adj)
    for r in range(8):
        for c in range(8):
            p = board[r][c]
            if p is None: continue
            bonus = int((7 - (abs(r-3.5) + abs(c-3.5))) * 2)
            score += bonus if p[0] == color else -bonus
    return score

def minimax(board, depth, alpha, beta, max_color, current_color,
            cr, ep, pst_adj, history_cache, killer_cache, aggression, hh_updates):
    if depth == 0:
        return evaluate(board, max_color, pst_adj, aggression), None
    moves = generate_legal_moves(board, current_color, cr, ep)
    if not moves:
        if in_check(board, current_color):
            return (-100000 + (10 - depth) if current_color == max_color
                    else 100000 - (10 - depth)), None
        return 0, None

    def score_move(m):
        s = 0
        if board[m[2]][m[3]] is not None: s += 10000
        s += history_cache.get((m[0], m[1], m[2], m[3]), 0) // 10
        for k in killer_cache.get(depth, []):
            if (k['from_r'], k['from_c'], k['to_r'], k['to_c']) == (m[0], m[1], m[2], m[3]):
                s += 5000; break
        return s
    moves.sort(key=score_move, reverse=True)

    best_move = None
    if current_color == max_color:
        max_eval = -math.inf
        for m in moves:
            nb = [row[:] for row in board]
            ncr, nep = make_move(nb, m, cr, ep)
            ev, _ = minimax(nb, depth-1, alpha, beta, max_color,
                            'b' if current_color == 'w' else 'w',
                            ncr, nep, pst_adj, history_cache, killer_cache,
                            aggression, hh_updates)
            if ev > max_eval: max_eval, best_move = ev, m
            alpha = max(alpha, ev)
            if beta <= alpha:
                k = (m[0], m[1], m[2], m[3])
                hh_updates[k] = hh_updates.get(k, 0) + depth * depth
                break
        return max_eval, best_move
    else:
        min_eval = math.inf
        for m in moves:
            nb = [row[:] for row in board]
            ncr, nep = make_move(nb, m, cr, ep)
            ev, _ = minimax(nb, depth-1, alpha, beta, max_color,
                            'b' if current_color == 'w' else 'w',
                            ncr, nep, pst_adj, history_cache, killer_cache,
                            aggression, hh_updates)
            if ev < min_eval: min_eval, best_move = ev, m
            beta = min(beta, ev)
            if beta <= alpha:
                k = (m[0], m[1], m[2], m[3])
                hh_updates[k] = hh_updates.get(k, 0) + depth * depth
                break
        return min_eval, best_move

def find_best_move(board, color, cr, ep, db, move_count=0, depth=3):
    if move_count < 12:
        ob = db.get_opening_move(db.board_hash(board))
        if ob is not None:
            legal = generate_legal_moves(board, color, cr, ep)
            if ob in legal:
                return ob, 'opening_book'

    pst_adj = db.get_pst_adjustments()
    history_cache = db.get_all_history()
    killer_cache = {d: db.get_killers(d) for d in range(depth + 1)}
    aggression = db.load_param('aggression', 1.0)
    hh_updates = {}
    _, move = minimax(board, depth, -math.inf, math.inf, color, color,
                      cr, ep, pst_adj, history_cache, killer_cache, aggression, hh_updates)
    return move, 'search'