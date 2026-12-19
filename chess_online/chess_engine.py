"""Pure chess rules. No dependencies."""

def initial_board():
    b = [[None]*8 for _ in range(8)]
    b[0] = ['bR','bN','bB','bQ','bK','bB','bN','bR']
    b[1] = ['bP']*8
    b[6] = ['wP']*8
    b[7] = ['wR','wN','wB','wQ','wK','wB','wN','wR']
    return b

def in_bounds(r, c): return 0 <= r < 8 and 0 <= c < 8

def find_king(board, color):
    for r in range(8):
        for c in range(8):
            if board[r][c] == color + 'K':
                return (r, c)
    return None

def is_square_attacked(board, r, c, by_color):
    dir_pawn = 1 if by_color == 'w' else -1
    for dc in (-1, 1):
        pr, pc = r + dir_pawn, c + dc
        if in_bounds(pr, pc) and board[pr][pc] == by_color + 'P':
            return True
    for dr, dc in [(-2,-1),(-2,1),(-1,-2),(-1,2),(1,-2),(1,2),(2,-1),(2,1)]:
        nr, nc = r+dr, c+dc
        if in_bounds(nr, nc) and board[nr][nc] == by_color + 'N':
            return True
    for dr in (-1,0,1):
        for dc in (-1,0,1):
            if dr == 0 and dc == 0: continue
            nr, nc = r+dr, c+dc
            if in_bounds(nr, nc) and board[nr][nc] == by_color + 'K':
                return True
    for dr, dc in [(-1,0),(1,0),(0,-1),(0,1)]:
        nr, nc = r+dr, c+dc
        while in_bounds(nr, nc):
            p = board[nr][nc]
            if p is not None:
                if p[0] == by_color and p[1] in ('R','Q'): return True
                break
            nr += dr; nc += dc
    for dr, dc in [(-1,-1),(-1,1),(1,-1),(1,1)]:
        nr, nc = r+dr, c+dc
        while in_bounds(nr, nc):
            p = board[nr][nc]
            if p is not None:
                if p[0] == by_color and p[1] in ('B','Q'): return True
                break
            nr += dr; nc += dc
    return False

def in_check(board, color):
    kp = find_king(board, color)
    if kp is None: return False
    return is_square_attacked(board, kp[0], kp[1], 'b' if color == 'w' else 'w')

def generate_pseudo_moves(board, color):
    moves = []
    for r in range(8):
        for c in range(8):
            p = board[r][c]
            if p is None or p[0] != color: continue
            pt = p[1]
            if pt == 'P':
                dir_pawn = -1 if color == 'w' else 1
                start_row = 6 if color == 'w' else 1
                promo_row = 0 if color == 'w' else 7
                nr = r + dir_pawn
                if in_bounds(nr, c) and board[nr][c] is None:
                    if nr == promo_row:
                        for pr in ('Q','R','B','N'):
                            moves.append((r,c,nr,c,pr,False,False))
                    else:
                        moves.append((r,c,nr,c,None,False,False))
                    if r == start_row:
                        nr2 = r + 2*dir_pawn
                        if in_bounds(nr2, c) and board[nr2][c] is None:
                            moves.append((r,c,nr2,c,None,False,False))
                for dc in (-1, 1):
                    nc = c + dc
                    if in_bounds(nr, nc) and board[nr][nc] is not None and board[nr][nc][0] != color:
                        if nr == promo_row:
                            for pr in ('Q','R','B','N'):
                                moves.append((r,c,nr,nc,pr,False,False))
                        else:
                            moves.append((r,c,nr,nc,None,False,False))
            elif pt == 'N':
                for dr, dc in [(-2,-1),(-2,1),(-1,-2),(-1,2),(1,-2),(1,2),(2,-1),(2,1)]:
                    nr, nc = r+dr, c+dc
                    if in_bounds(nr, nc) and (board[nr][nc] is None or board[nr][nc][0] != color):
                        moves.append((r,c,nr,nc,None,False,False))
            elif pt in ('B','R','Q'):
                dirs = []
                if pt in ('B','Q'): dirs += [(-1,-1),(-1,1),(1,-1),(1,1)]
                if pt in ('R','Q'): dirs += [(-1,0),(1,0),(0,-1),(0,1)]
                for dr, dc in dirs:
                    nr, nc = r+dr, c+dc
                    while in_bounds(nr, nc):
                        if board[nr][nc] is None:
                            moves.append((r,c,nr,nc,None,False,False))
                        else:
                            if board[nr][nc][0] != color:
                                moves.append((r,c,nr,nc,None,False,False))
                            break
                        nr += dr; nc += dc
            elif pt == 'K':
                for dr in (-1,0,1):
                    for dc in (-1,0,1):
                        if dr == 0 and dc == 0: continue
                        nr, nc = r+dr, c+dc
                        if in_bounds(nr, nc) and (board[nr][nc] is None or board[nr][nc][0] != color):
                            moves.append((r,c,nr,nc,None,False,False))
    return moves

def generate_legal_moves(board, color, castling_rights, ep_target):
    pseudo = generate_pseudo_moves(board, color)
    legal = []
    for m in pseudo:
        fr, fc, tr, tc, promo = m[0], m[1], m[2], m[3], m[4]
        nb = [row[:] for row in board]
        piece = nb[fr][fc]
        captured = nb[tr][tc]
        nb[tr][tc] = nb[fr][fc]
        nb[fr][fc] = None
        if piece and piece[1] == 'P':
            if ep_target is not None and (tr, tc) == ep_target and captured is None:
                dir_pawn = -1 if color == 'w' else 1
                nb[tr - dir_pawn][tc] = None
            if promo:
                nb[tr][tc] = color + promo
        if not in_check(nb, color):
            legal.append(m)
    if not in_check(board, color):
        kp = find_king(board, color)
        if kp:
            kr, kc = kp
            enemy = 'b' if color == 'w' else 'w'
            if castling_rights.get(color + 'K'):
                if board[kr][5] is None and board[kr][6] is None and board[kr][7] == color + 'R':
                    if not is_square_attacked(board, kr, 5, enemy) and \
                       not is_square_attacked(board, kr, 6, enemy):
                        legal.append((kr,kc,kr,6,None,True,False))
            if castling_rights.get(color + 'Q'):
                if board[kr][3] is None and board[kr][2] is None and board[kr][1] is None and board[kr][0] == color + 'R':
                    if not is_square_attacked(board, kr, 3, enemy) and \
                       not is_square_attacked(board, kr, 2, enemy):
                        legal.append((kr,kc,kr,2,None,True,False))
    return legal

def make_move(board, move, castling_rights, ep_target):
    fr, fc, tr, tc, promo, is_castle, is_ep = move
    piece = board[fr][fc]
    captured = board[tr][tc]
    new_cr = dict(castling_rights)
    new_ep = None
    if is_castle:
        board[tr][tc] = piece; board[fr][fc] = None
        if tc == 6:
            board[fr][5] = board[fr][7]; board[fr][7] = None
        else:
            board[fr][3] = board[fr][0]; board[fr][0] = None
        new_cr[piece[0] + 'K'] = False
        new_cr[piece[0] + 'Q'] = False
    else:
        board[tr][tc] = piece; board[fr][fc] = None
        if promo: board[tr][tc] = piece[0] + promo
        if piece[1] == 'P' and is_ep:
            dir_pawn = -1 if piece[0] == 'w' else 1
            board[tr - dir_pawn][tc] = None
        if piece[1] == 'P' and abs(tr - fr) == 2:
            new_ep = ((fr + tr)//2, fc)
        if piece[1] == 'K':
            new_cr[piece[0] + 'K'] = False
            new_cr[piece[0] + 'Q'] = False
        if piece[1] == 'R':
            if fc == 0: new_cr[piece[0] + 'Q'] = False
            elif fc == 7: new_cr[piece[0] + 'K'] = False
        if captured and captured[1] == 'R':
            if tc == 0: new_cr[captured[0] + 'Q'] = False
            elif tc == 7: new_cr[captured[0] + 'K'] = False
    return new_cr, new_ep