const PIECES = {
  wK: '\u2654', wQ: '\u2655', wR: '\u2656', wB: '\u2657', wN: '\u2658', wP: '\u2659',
  bK: '\u265A', bQ: '\u265B', bR: '\u265C', bB: '\u265D', bN: '\u265E', bP: '\u265F',
};

let state = {
  board: null,
  turn: 'w',
  legalMoves: [],
  selected: null,
  gameOver: false,
  lastMove: null,
  thinking: false,
};

const boardEl = document.getElementById('board');
const statusEl = document.getElementById('status');
const statsEl = document.getElementById('stats');
const newGameBtn = document.getElementById('new-game');
const refreshStatsBtn = document.getElementById('refresh-stats');

function render() {
  boardEl.innerHTML = '';
  if (!state.board) return;
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const sq = document.createElement('div');
      sq.className = 'square ' + ((r + c) % 2 === 0 ? 'light' : 'dark');
      if (state.lastMove) {
        const lm = state.lastMove;
        if ((lm.from[0] === r && lm.from[1] === c) ||
            (lm.to[0] === r && lm.to[1] === c)) {
          sq.classList.add('last-move');
        }
      }
      if (state.selected && state.selected[0] === r && state.selected[1] === c) {
        sq.classList.add('selected');
      }
      if (state.selected) {
        const moveHere = state.legalMoves.find(m =>
          m.from[0] === state.selected[0] && m.from[1] === state.selected[1] &&
          m.to[0] === r && m.to[1] === c);
        if (moveHere) {
          sq.classList.add('legal');
          if (state.board[r][c]) sq.classList.add('capture');
        }
      }
      const piece = state.board[r][c];
      if (piece) sq.textContent = PIECES[piece];
      sq.addEventListener('click', () => onSquareClick(r, c));
      if (state.gameOver || state.thinking || state.turn !== 'w') {
        sq.classList.add('locked');
      }
      boardEl.appendChild(sq);
    }
  }
}

function onSquareClick(r, c) {
  if (state.gameOver || state.thinking || state.turn !== 'w') return;
  if (state.selected) {
    const match = state.legalMoves.find(m =>
      m.from[0] === state.selected[0] && m.from[1] === state.selected[1] &&
      m.to[0] === r && m.to[1] === c);
    if (match) {
      submitMove(state.selected, [r, c]);
      return;
    }
  }
  const p = state.board[r][c];
  if (p && p[0] === 'w') {
    state.selected = [r, c];
  } else {
    state.selected = null;
  }
  render();
}

async function submitMove(from, to) {
  state.thinking = true;
  state.selected = null;
  statusEl.textContent = 'AI thinking...';
  render();
  try {
    const res = await fetch('/api/move', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ from, to }),
    });
    const data = await res.json();
    if (!res.ok) {
      statusEl.textContent = data.error || 'Move failed';
      state.thinking = false;
      render();
      return;
    }
    applyState(data);
  } catch (e) {
    statusEl.textContent = 'Network error: ' + e.message;
    state.thinking = false;
    render();
  }
}

function applyState(data) {
  state.board = data.board;
  state.turn = data.turn;
  state.legalMoves = data.legal_moves || [];
  state.gameOver = data.game_over;
  state.lastMove = data.last_move;
  state.thinking = false;
  state.selected = null;
  let msg = data.status_message || '';
  if (data.ai_move) {
    const src = data.ai_move.source === 'opening_book' ? 'opening book' : 'search';
    msg += '  (AI: ' + src + ')';
  }
  statusEl.textContent = msg;
  render();
  if (data.game_over) refreshStats();
}

async function newGame() {
  state.selected = null;
  state.thinking = true;
  statusEl.textContent = 'Starting new game...';
  try {
    const res = await fetch('/api/new_game', { method: 'POST' });
    const data = await res.json();
    applyState(data);
    refreshStats();
  } catch (e) {
    statusEl.textContent = 'Error starting game: ' + e.message;
    state.thinking = false;
  }
}

async function refreshStats() {
  try {
    const res = await fetch('/api/stats');
    const s = await res.json();
    const text =
      'Games:        ' + s.games + '\n' +
      'AI wins:      ' + s.ai_wins + '\n' +
      'AI win rate:  ' + s.ai_win_rate.toFixed(1) + '%\n' +
      'White wins:   ' + s.white_wins + '\n' +
      'Black wins:   ' + s.black_wins + '\n' +
      'Draws:        ' + s.draws + '\n\n' +
      'History entries:  ' + s.history_entries + '\n' +
      'Opening book:     ' + s.opening_entries + '\n' +
      'Aggression:       ' + s.aggression.toFixed(2);
    statsEl.textContent = text;
  } catch (e) {
    statsEl.textContent = 'Stats unavailable';
  }
}

newGameBtn.addEventListener('click', newGame);
refreshStatsBtn.addEventListener('click', refreshStats);
newGame();
refreshStats();