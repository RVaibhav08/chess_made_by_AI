"""SQLite-backed learning. Thread-safe for Flask."""

import sqlite3, json, threading, os
from datetime import datetime

PIECE_VALUES = {'P': 100, 'N': 320, 'B': 330, 'R': 500, 'Q': 900, 'K': 20000}

class LearningDB:
    def __init__(self, db_path=None):
        self.db_path = db_path or os.environ.get('CHESS_DB_PATH', 'chess_learning.db')
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def _init_schema(self):
        c = self.conn.cursor()
        c.executescript("""
            CREATE TABLE IF NOT EXISTS games (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT, result TEXT, ai_color TEXT, num_moves INTEGER
            );
            CREATE TABLE IF NOT EXISTS moves (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER, move_number INTEGER,
                from_r INTEGER, from_c INTEGER, to_r INTEGER, to_c INTEGER,
                promotion TEXT, color TEXT, board_hash TEXT
            );
            CREATE TABLE IF NOT EXISTS history_heuristic (
                from_r INTEGER, from_c INTEGER, to_r INTEGER, to_c INTEGER,
                score INTEGER DEFAULT 0,
                PRIMARY KEY (from_r, from_c, to_r, to_c)
            );
            CREATE TABLE IF NOT EXISTS killer_moves (
                depth INTEGER, from_r INTEGER, from_c INTEGER, to_r INTEGER, to_c INTEGER,
                score INTEGER DEFAULT 0,
                PRIMARY KEY (depth, from_r, from_c, to_r, to_c)
            );
            CREATE TABLE IF NOT EXISTS opening_book (
                position_hash TEXT,
                move_from_r INTEGER, move_from_c INTEGER,
                move_to_r INTEGER, move_to_c INTEGER, promotion TEXT,
                wins INTEGER DEFAULT 0, losses INTEGER DEFAULT 0, draws INTEGER DEFAULT 0,
                PRIMARY KEY (position_hash, move_from_r, move_from_c, move_to_r, move_to_c)
            );
            CREATE TABLE IF NOT EXISTS pst_adjustments (
                piece_type TEXT, color TEXT, square_r INTEGER, square_c INTEGER,
                adjustment INTEGER DEFAULT 0,
                PRIMARY KEY (piece_type, color, square_r, square_c)
            );
            CREATE TABLE IF NOT EXISTS parameters (key TEXT PRIMARY KEY, value TEXT);
        """)
        self.conn.commit()

    def board_hash(self, board):
        s = "".join(board[r][c] or ".." for r in range(8) for c in range(8))
        return str(hash(s))

    def record_game(self, moves, boards_before, ai_color, result):
        with self._lock:
            cur = self.conn.cursor()
            cur.execute("INSERT INTO games (timestamp,result,ai_color,num_moves) VALUES (?,?,?,?)",
                        (datetime.now().isoformat(), result, ai_color, len(moves)))
            gid = cur.lastrowid
            for i, m in enumerate(moves):
                color = 'w' if i % 2 == 0 else 'b'
                bh = self.board_hash(boards_before[i]) if i < len(boards_before) else ""
                cur.execute("""INSERT INTO moves (game_id,move_number,from_r,from_c,to_r,to_c,
                    promotion,color,board_hash) VALUES (?,?,?,?,?,?,?,?,?)""",
                    (gid, i+1, m[0], m[1], m[2], m[3], m[4], color, bh))
            self.conn.commit()
            return gid

    def update_history(self, move, delta):
        with self._lock:
            self.conn.execute("""INSERT INTO history_heuristic (from_r,from_c,to_r,to_c,score)
                VALUES (?,?,?,?,?) ON CONFLICT(from_r,from_c,to_r,to_c)
                DO UPDATE SET score=score+?""",
                (move[0], move[1], move[2], move[3], delta, delta))
            self.conn.commit()

    def get_all_history(self):
        rows = self.conn.execute("SELECT * FROM history_heuristic").fetchall()
        return {(r['from_r'], r['from_c'], r['to_r'], r['to_c']): r['score'] for r in rows}

    def get_killers(self, depth):
        rows = self.conn.execute(
            "SELECT * FROM killer_moves WHERE depth=? ORDER BY score DESC LIMIT 4", (depth,)).fetchall()
        return [dict(r) for r in rows]

    def update_opening(self, pos_hash, move, result):
        w = 1 if result == 'w' else 0
        l = 1 if result == 'b' else 0
        d = 1 if result == 'draw' else 0
        with self._lock:
            self.conn.execute("""INSERT INTO opening_book
                (position_hash,move_from_r,move_from_c,move_to_r,move_to_c,promotion,wins,losses,draws)
                VALUES (?,?,?,?,?,?,?,?,?)
                ON CONFLICT(position_hash,move_from_r,move_from_c,move_to_r,move_to_c)
                DO UPDATE SET wins=wins+?,losses=losses+?,draws=draws+?""",
                (pos_hash, move[0], move[1], move[2], move[3], move[4], w, l, d, w, l, d))
            self.conn.commit()

    def get_opening_move(self, pos_hash):
        row = self.conn.execute("""SELECT * FROM opening_book WHERE position_hash=?
            ORDER BY (wins + 0.5*draws) / (wins + losses + draws + 0.001) DESC LIMIT 1""",
            (pos_hash,)).fetchone()
        if not row: return None
        return (row['move_from_r'], row['move_from_c'], row['move_to_r'],
                row['move_to_c'], row['promotion'], False, False)

    def update_pst(self, pt, color, r, c, delta):
        with self._lock:
            row = self.conn.execute(
                "SELECT adjustment FROM pst_adjustments WHERE piece_type=? AND color=? AND square_r=? AND square_c=?",
                (pt, color, r, c)).fetchone()
            cur = row['adjustment'] if row else 0
            new = max(-40, min(40, cur + delta))
            self.conn.execute("""INSERT INTO pst_adjustments (piece_type,color,square_r,square_c,adjustment)
                VALUES (?,?,?,?,?) ON CONFLICT(piece_type,color,square_r,square_c)
                DO UPDATE SET adjustment=?""", (pt, color, r, c, new, new))
            self.conn.commit()

    def get_pst_adjustments(self):
        rows = self.conn.execute("SELECT * FROM pst_adjustments").fetchall()
        return {(r['piece_type'], r['color'], r['square_r'], r['square_c']): r['adjustment'] for r in rows}

    def save_param(self, k, v):
        with self._lock:
            self.conn.execute("""INSERT INTO parameters (key,value) VALUES (?,?)
                ON CONFLICT(key) DO UPDATE SET value=?""", (k, json.dumps(v), json.dumps(v)))
            self.conn.commit()

    def load_param(self, k, default=None):
        row = self.conn.execute("SELECT value FROM parameters WHERE key=?", (k,)).fetchone()
        return json.loads(row['value']) if row else default

    def get_stats(self):
        c = self.conn
        games = c.execute("SELECT COUNT(*) FROM games").fetchone()[0]
        w = c.execute("SELECT COUNT(*) FROM games WHERE result='w'").fetchone()[0]
        b = c.execute("SELECT COUNT(*) FROM games WHERE result='b'").fetchone()[0]
        d = c.execute("SELECT COUNT(*) FROM games WHERE result='draw'").fetchone()[0]
        ai_games = c.execute("SELECT COUNT(*) FROM games WHERE ai_color IS NOT NULL").fetchone()[0]
        ai_wins = c.execute("SELECT COUNT(*) FROM games WHERE ai_color=result").fetchone()[0]
        hh = c.execute("SELECT COUNT(*) FROM history_heuristic").fetchone()[0]
        ob = c.execute("SELECT COUNT(*) FROM opening_book").fetchone()[0]
        return {'games': games, 'white_wins': w, 'black_wins': b, 'draws': d,
                'ai_games': ai_games, 'ai_wins': ai_wins,
                'ai_win_rate': (ai_wins / ai_games * 100) if ai_games else 0,
                'history_entries': hh, 'opening_entries': ob,
                'aggression': self.load_param('aggression', 1.0)}


def learn_from_game(db, moves, boards_before, ai_color, result):
    ai_won = (ai_color == result)
    ai_lost = (result != 'draw' and not ai_won)
    summary = {'ai_won': ai_won, 'ai_lost': ai_lost,
               'opening_updated': 0, 'history_updated': 0, 'pst_updated': 0}

    opening_limit = min(10, len(moves))
    for i in range(opening_limit):
        if i >= len(boards_before): break
        color = 'w' if i % 2 == 0 else 'b'
        if color == ai_color:
            db.update_opening(db.board_hash(boards_before[i]), moves[i], result)
            summary['opening_updated'] += 1

    delta = 15 if ai_won else (-8 if ai_lost else 2)
    for i, m in enumerate(moves):
        if (i % 2 == 0 and ai_color == 'w') or (i % 2 == 1 and ai_color == 'b'):
            db.update_history(m, delta)
            summary['history_updated'] += 1

    for i in range(len(boards_before) - 1):
        post = boards_before[i + 1]
        for r in range(8):
            for c in range(8):
                p = post[r][c]
                if p and p[0] == ai_color:
                    if ai_won: db.update_pst(p[1], ai_color, r, c, 1); summary['pst_updated'] += 1
                    elif ai_lost: db.update_pst(p[1], ai_color, r, c, -1); summary['pst_updated'] += 1

    aggr = db.load_param('aggression', 1.0)
    if ai_lost: aggr = min(2.0, aggr + 0.05)
    elif ai_won: aggr = max(0.5, aggr - 0.02)
    db.save_param('aggression', aggr)
    summary['aggression'] = aggr
    return summary