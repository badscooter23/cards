// The frontend never implements game legality. All actions go through Rust.
const $ = id => document.getElementById(id);
const suitNames = ['Spades', 'Hearts', 'Diamonds', 'Clubs'];
const suitSymbols = ['♠', '♥', '♦', '♣'];
const customFaces = new Map();
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
const congratulations = [
  'Beautifully played!',
  'You played that well!',
  'That was a fine win!',
  'Nicely done!',
  'A well-earned victory!',
  'You made it look easy!',
  'Every card in its place!',
  'What a finish!'
];
let customBack = null, state = null, geometry = null, drag = null, busy = false;
let finishing = false, selection = null;
let loadedAt = performance.now();
let saved = null, lastMode = null;
const appWindow = window.__TAURI__?.window?.getCurrentWindow();

async function invoke(command, payload = {}) {
  if (window.__TAURI__?.core) return window.__TAURI__.core.invoke('dispatch', { command, payload });
  // Browser development preview only; the desktop application uses Tauri IPC.
  const response = await fetch('/api', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ command, payload })
  });
  const result = await response.json();
  if (!result.ok) throw new Error(result.error);
  return result.value;
}

function say(message) { $('message').textContent = message; }
function time(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
}
function promptForMove() {
  if (state.won) return 'You won! Your statistics have been saved.';
  if (state.game_id === 'yukon' && state.blocked) return 'No legal moves left in Yukon.';
  if (state.blocked) return 'No plays left. Undo a move or start a new deal.';
  if (state.layout === 'pyramid') return 'Pair exposed cards to make 13. Kings clear alone.';
  if (state.layout === 'tripeaks') return 'Choose one rank above or below the waste, or draw.';
  if (state.layout === 'spider') return 'Build suited runs from king to ace. Click the stock to deal.';
  if (state.game_id === 'yukon') return 'Drag any face-up card and the cards below it.';
  return 'Ready for your next move.';
}

function setState(value) {
  // A preview server can keep an older three-game bridge alive across a UI update.
  if (!value.progress) {
    value.layout = 'columns';
    value.slots = [];
    value.stock_action = value.draw_count ? 'draw' : null;
    value.can_draw = value.stock > 0 || value.waste.length > 0;
    value.foundation_returns = !!value.draw_count;
    value.progress = {done:value.foundations.reduce((n,p)=>n+p.length,0), total:52, unit:'cards'};
  }
  saved = null;
  $('home').hidden = true;
  document.body.classList.remove('at-home');
  const justWon = value.won && !state?.won;
  state = value;
  loadedAt = performance.now();
  if (justWon) describeWin();
  render();
  if (!state.won) $('confetti').replaceChildren();
  if (justWon) celebrate();
  if (state.game_id === 'yukon' && state.blocked) {
    $('blocked-detail').textContent = state.can_undo
      ? 'Undo the last move to try a different path.'
      : 'This deal has no opening move. Try a new game.';
    $('blocked-undo').hidden = !state.can_undo;
    $('blocked-new').classList.toggle('primary', !state.can_undo);
    $('blocked-dialog').showModal();
  }
}

function describeWin() {
  const title = $('win-title');
  const choices = congratulations.filter(message => message !== title.textContent);
  title.textContent = choices[Math.floor(Math.random() * choices.length)];

  const {streak, previous_best: previousBest} = state.victory ?? {};
  const streakLine = $('win-streak');
  streakLine.hidden = !streak;
  streakLine.textContent = streak === 1
    ? `A new winning streak in ${state.title}!`
    : `${streak} wins in a row in ${state.title}!`;

  const milestone = $('win-milestone');
  milestone.hidden = !(streak >= 3);
  if (streak >= 20) milestone.textContent = 'An extraordinary run. Take a bow!';
  else if (streak >= 10) milestone.textContent = 'Double digits! That takes real consistency.';
  else if (streak >= 5) milestone.textContent = 'You’re on a roll. Keep it going!';
  else milestone.textContent = 'You’ve got momentum!';

  const record = $('win-record');
  const newBest = streak > previousBest;
  const tiedBest = streak > 1 && streak === previousBest;
  record.hidden = !newBest && !tiedBest;
  if (newBest) {
    record.textContent = previousBest === 0
      ? 'Your first win in this mode!'
      : `New personal best! You beat your longest streak of ${previousBest}.`;
  } else if (tiedBest) {
    record.textContent = 'You matched your longest winning streak!';
  }
}

async function command(name, payload = {}) {
  if (busy) return;
  if (selection) {
    selection = null;
    $('table').querySelector('.selected')?.classList.remove('selected');
  }
  busy = true;
  try {
    const value = await invoke(name, payload);
    setState(value);
    if (value.auto_finish?.length) await finishGame(value.auto_finish);
    say(promptForMove());
  } catch (error) {
    const message = String(error.message || error);
    if (!$('home').hidden) $('home-error').textContent = message;
    else say(message);
    if (state) $('game-select').value = state.game_id;
  }
  finally {
    busy = false;
    if (finishing) {
      finishing = false;
      updateControls();
    }
  }
}

function updateControls() {
  $('new-game').disabled = finishing;
  $('exit').disabled = finishing;
  $('game-select').disabled = finishing;
  $('undo').disabled = finishing || !state.can_undo || state.won;
}

async function finishGame(moves) {
  finishing = true;
  updateControls();
  say('Moving the remaining cards to the foundations…');
  for (const move of moves) {
    if (move.kind === 'move') await animateFoundationMove(move);
    setState(await invoke('action', move));
    if (move.kind === 'draw' && !reducedMotion.matches) {
      await new Promise(resolve => setTimeout(resolve, 120));
    }
  }
}

function findPileElement(selector, attribute, pile) {
  return Array.from($('table').querySelectorAll(selector)).find(element => {
    const address = JSON.parse(element.dataset[attribute]);
    return address.kind === pile.kind && address.index === pile.index;
  });
}

async function animateFoundationMove({source, target}) {
  if (reducedMotion.matches) return;
  const card = findPileElement('[data-source][data-count="1"]', 'source', source);
  const foundation = findPileElement('[data-target]', 'target', target);
  if (!card || !foundation) return;

  const area = $('play-area');
  const viewport = area.getBoundingClientRect();
  const destination = foundation.getBoundingClientRect();
  if (destination.top < viewport.top) area.scrollTop = 0;
  const from = card.getBoundingClientRect();
  const to = foundation.getBoundingClientRect();
  const startY = Math.max(viewport.top - from.height, Math.min(from.top, viewport.bottom));
  const flyingCard = cardElement(card.dataset.code, null, 0, from.left, startY);
  flyingCard.classList.add('foundation-flight');
  flyingCard.setAttribute('aria-hidden', 'true');
  card.classList.add('moving');
  document.body.append(flyingCard);
  try {
    await flyingCard.animate([
      {transform: 'translate(0, 0)'},
      {transform: `translate(${to.left - from.left}px, ${to.top - startY}px)`}
    ], {duration: 165, easing: 'ease-out', fill: 'forwards'}).finished;
  } finally {
    card.classList.remove('moving');
    flyingCard.remove();
  }
}

function celebrate() {
  if (reducedMotion.matches) return;
  const layer = $('confetti');
  const colors = ['#ffcf71', '#ff778f', '#9ef1bf', '#79d9ff', '#d6b0ff', '#fff4da'];
  for (let index = 0; index < 80; index++) {
    const piece = document.createElement('span');
    const x = Math.random() * 100;
    const drift = Math.random() * 240 - 120;
    piece.style.left = x + '%';
    piece.style.backgroundColor = colors[index % colors.length];
    layer.append(piece);
    piece.animate([
      {transform: 'translateY(-20px) rotate(0deg)', opacity: 1},
      {opacity: 1, offset: .8},
      {transform: `translate(${drift}px, 105vh) rotate(${360 + Math.random() * 720}deg)`, opacity: 0}
    ], {duration: 1700 + Math.random() * 1000, delay: Math.random() * 400, easing: 'ease-in',
        fill: 'backwards'}).finished.then(() => piece.remove(), () => piece.remove());
  }
}

function picture(code) {
  const name = code || 'back';
  const url = name === 'back' ? customBack : customFaces.get(name);
  const defaultUrl = 'assets/cards/' + name + '.png';
  const img = document.createElement('img');
  img.src = url || defaultUrl;
  img.alt = code ? code : 'Face-down card';
  img.draggable = false;
  if (url) img.addEventListener('error', () => { img.src = defaultUrl; }, { once: true });
  return img;
}

function frame(label, target, mark = '') {
  const outer = document.createElement('div');
  outer.className = 'pile-frame';
  const heading = document.createElement('div');
  heading.className = 'pile-label'; heading.textContent = label;
  const pile = document.createElement('div');
  pile.className = 'pile';
  if (target) pile.dataset.target = JSON.stringify(target);
  if (mark) {
    const empty = document.createElement('div');
    empty.className = 'empty-mark'; empty.textContent = mark; pile.append(empty);
  }
  outer.append(heading, pile);
  return {outer, pile};
}

function cardElement(code, source, count, x = 0, y = 0, clickable = false) {
  const card = document.createElement(source || clickable ? 'button' : 'div');
  card.className = 'card ' + (code ? 'face-up' : 'face-down');
  card.style.left = x + 'px'; card.style.top = y + 'px';
  card.append(picture(code));
  if (source) {
    card.type = 'button';
    card.dataset.source = JSON.stringify(source);
    card.dataset.count = String(count); card.dataset.code = code;
    card.setAttribute('aria-label', code + (count > 1 ? ', move ' + count + ' cards' : ''));
  }
  return card;
}

function updateGeometry() {
  const slots = state.slots;
  const n = slots.length ? Math.max(...slots.map(s => s.x2)) / 2 + 1 : state.tableau.length;
  const area = $('play-area');
  const width = Math.min(1700, area.clientWidth) - 44;
  const mode = $('card-size').value;
  const gap = slots.length || n === 10 ? 10 : mode === 'large' ? 12 : 18;
  let maximum = {compact: 96, standard: 130, large: 168}[mode];
  // FreeCell starts with all seven rows face up. Fit the opening table
  // vertically when possible, without covering the suit indices.
  if (slots.length && mode !== 'large') {
    const rows = Math.max(...slots.map(s => s.row));
    maximum = Math.min(maximum, Math.max(56, (area.clientHeight - 165) / (2.8 + rows * .71))
                       * (mode === 'compact' ? .8 : 1));
  }
  if ((state.cells.length || state.game_id === 'yukon') && mode !== 'large') {
    maximum = Math.min(maximum, Math.max(68, (area.clientHeight - 180) / (2.8 + 6 * .63)));
  }
  const cardWidth = Math.max(45, Math.min(maximum, (width - (n-1)*gap)/n));
  $('table').style.minWidth = (cardWidth*n + gap*(n-1) + 44) + 'px';
  geometry = { w: cardWidth, h: cardWidth * 1.4, backStep: cardWidth * .15,
               faceStep: cardWidth * .63, gap };
  document.documentElement.style.setProperty('--columns', n);
  document.documentElement.style.setProperty('--gap', gap + 'px');
  document.documentElement.style.setProperty('--card-width', cardWidth + 'px');
}

function render() {
  if (!state) return;
  updateGeometry();
  $('game-title').textContent = state.title;
  $('seed').textContent = 'Deal #' + state.seed;
  $('moves').textContent = state.moves + ' moves';
  const {done,total,unit} = state.progress;
  $('progress').textContent = `${done} / ${total} ${unit}`;
  updateControls();
  $('win').hidden = !state.won;
  $('game-select').value = state.game_id;
  $('elapsed').textContent = time(state.elapsed);
  const top = $('top-piles');
  top.replaceChildren();
  $('table').classList.toggle('clearing', !!state.slots.length);
  if (state.stock_action) top.append(stockPile());
  if (state.slots.length) {
    renderSlots(top);
    return;
  }
  if (state.layout === 'spider') {
    top.append(document.createElement('div'));
    for (let i = 0; i < 8; i++) {
      const run = frame('RUN ' + (i+1), null, 'K');
      if (state.completed_runs[i]) {
        const code = 'K' + 'shdc'[state.completed_runs[i]-1];
        run.pile.append(cardElement(code, null, 0));
      }
      top.append(run.outer);
    }
  } else if (state.stock_action === 'draw') {
    const waste = frame('WASTE', null);
    const cards = state.waste.slice(-state.draw_count);
    cards.forEach((code, i) => waste.pile.append(cardElement(code,
      i === cards.length-1 ? {kind: 'waste'} : null, 1, i*geometry.w*.35)));
    top.append(waste.outer, document.createElement('div'));
  } else {
    state.cells.forEach((code, i) => {
      const cell = frame('FREE CELL '+(i+1), {kind:'cell',index:i}, '○');
      if (code) cell.pile.append(cardElement(code, {kind:'cell',index:i}, 1));
      top.append(cell.outer);
    });
    while (top.childElementCount + state.foundations.length < state.tableau.length) {
      top.append(document.createElement('div'));
    }
  }
  state.foundations.forEach((cards, i) => {
    const target = {kind:'foundation',index:i+1};
    const foundation = frame(suitNames[i].toUpperCase(), target, suitSymbols[i]);
    if (cards.length) foundation.pile.append(cardElement(cards.at(-1),
      state.foundation_returns ? target : null, 1));
    top.append(foundation.outer);
  });
  const tableau = $('tableau'); tableau.replaceChildren();
  tableau.style.removeProperty('height');
  tableau.style.removeProperty('width');
  state.tableau.forEach((cards,i) => {
    const source = {kind:'tableau',index:i};
    const column = frame(String(i+1), source);
    let y = 0;
    cards.forEach((code,j) => {
      column.pile.append(cardElement(code, code ? source : null, cards.length-j, 0, y));
      if (j < cards.length-1) y += code ? geometry.faceStep : geometry.backStep;
    });
    column.pile.style.height = (y+geometry.h)+'px';
    tableau.append(column.outer);
  });
}

function stockPile() {
  const deal = state.stock_action === 'deal';
  const label = deal ? 'DEALS · ' + state.stock/10 : 'STOCK · ' + state.stock;
  const stock = frame(label, null, state.stock ? '' : state.can_draw ? '↻' : '–');
  const button = document.createElement('button');
  button.className = 'stock-button'; button.type = 'button';
  button.disabled = !state.can_draw || state.won;
  button.setAttribute('aria-label', deal ? 'Deal a row' : state.stock ? 'Draw from stock' : 'Recycle waste');
  if (state.stock) button.append(cardElement(null, null, 0));
  button.addEventListener('click', () => command('action', {kind:'draw'}));
  stock.pile.append(button);
  return stock.outer;
}

function chooseCard(pick, code) {
  if (busy || state.won) return;
  if (state.layout === 'tripeaks') {
    command('action', {kind:'play', index:pick.index});
  } else if (code[0] === 'K') {
    command('action', {kind:'remove', first:pick});
  } else if (!selection) {
    selection = pick;
    render();
    say(code + ' selected. Choose its partner or press Escape.');
  } else if (selection.kind === pick.kind && selection.index === pick.index) {
    selection = null; render(); say(promptForMove());
  } else {
    command('action', {kind:'remove', first:selection, second:pick});
  }
}

function layoutCard(code, pick, x = 0, y = 0) {
  const button = cardElement(code, null, 0, x, y, !!pick);
  if (!pick) {
    button.classList.add('covered');
    return button;
  }
  button.type = 'button';
  button.classList.add('playable');
  button.setAttribute('aria-label', code + (pick.kind === 'waste' ? ' on waste' : ''));
  if (selection?.kind === pick.kind && selection.index === pick.index) button.classList.add('selected');
  button.addEventListener('click', () => chooseCard(pick, code));
  return button;
}

function renderSlots(top) {
  const tableau = $('tableau');
  tableau.replaceChildren();
  const {w,h,gap} = geometry;
  const step = w * .71;
  tableau.style.width = (Math.max(...state.slots.map(s => s.x2)) * (w+gap)/2 + w) + 'px';
  tableau.style.height = (Math.max(...state.slots.map(s => s.row)) * step + h) + 'px';
  state.slots.forEach((slot,index) => {
    if (slot.empty) return;
    const pick = slot.exposed ? {kind:'slot',index} : null;
    tableau.append(layoutCard(slot.card, pick, slot.x2*(w+gap)/2, slot.row*step));
  });
  const waste = frame('WASTE', null);
  const pyramid = state.layout === 'pyramid';
  if (pyramid) $('game-title').textContent += ' · Pass ' + (3-state.recycles_left) + ' of 3';
  if (state.waste.length) {
    waste.pile.append(layoutCard(state.waste.at(-1), pyramid ? {kind:'waste'} : null));
  }
  top.append(waste.outer);
}

function clearDrag() {
  if (!drag) return;
  if (drag.frame) cancelAnimationFrame(drag.frame);
  drag.preview?.remove();
  drag.elements.forEach(el => el.classList.remove('moving'));
  drag = null;
}
function scrollDrag() {
  if (!drag?.preview) return;
  const area = $('play-area'), bounds = area.getBoundingClientRect();
  if (drag.pointerY < bounds.top + 42) area.scrollTop -= 12;
  else if (drag.pointerY > bounds.bottom - 42) area.scrollTop += 12;
  drag.frame = requestAnimationFrame(scrollDrag);
}
$('table').addEventListener('pointerdown', event => {
  if (busy || state?.won || event.button !== 0) return;
  const card = event.target.closest('[data-source]');
  if (!card) return;
  const bounds = card.getBoundingClientRect();
  const source = JSON.parse(card.dataset.source);
  const count = Number(card.dataset.count);
  const siblings = Array.from(card.parentElement.querySelectorAll('[data-source]'));
  const elements = source.kind === 'tableau' ? siblings.slice(-count) : [card];
  drag = {source, count, x: event.clientX, y: event.clientY, dx: event.clientX-bounds.left,
          dy: event.clientY-bounds.top, elements, preview: null, pointerY: event.clientY, frame: null};
});
window.addEventListener('pointermove', event => {
  if (!drag) return;
  drag.pointerY = event.clientY;
  if (!drag.preview && Math.hypot(event.clientX-drag.x,event.clientY-drag.y) < 5) return;
  if (!drag.preview) {
    drag.preview = document.createElement('div');
    drag.preview.className = 'drag-preview';
    drag.elements.forEach((el,i) => {
      el.classList.add('moving');
      drag.preview.append(cardElement(el.dataset.code,null,0,0,i*geometry.faceStep));
    });
    document.body.append(drag.preview);
    drag.frame = requestAnimationFrame(scrollDrag);
  }
  drag.preview.style.left = event.clientX-drag.dx+'px';
  drag.preview.style.top = event.clientY-drag.dy+'px';
});
window.addEventListener('pointerup', event => {
  if (!drag) return;
  const current = drag;
  const hit = current.preview ? document.elementFromPoint(event.clientX,event.clientY)?.closest('[data-target]') : null;
  clearDrag();
  if (hit) command('action', {kind:'move',source:current.source,
    target:JSON.parse(hit.dataset.target),count:current.count});
});
window.addEventListener('pointercancel', clearDrag);
window.addEventListener('blur', clearDrag);
$('table').addEventListener('dblclick', event => {
  const card = event.target.closest('[data-source]');
  if (!state?.foundations.length || !card || Number(card.dataset.count)!==1 || state?.won) return;
  const source = JSON.parse(card.dataset.source);
  if (source.kind === 'foundation') return;
  const suit = 'shdc'.indexOf(card.dataset.code.slice(-1))+1;
  command('action',{kind:'move',source,target:{kind:'foundation',index:suit},count:1});
});

function dealSummary(game) {
  return `${game.title} · Deal #${game.seed} · ${game.moves} moves · ${time(game.elapsed)} played`;
}

function showHome(checkpoint, exited) {
  saved = checkpoint;
  lastMode = state?.game_id || saved?.game_id || lastMode;
  state = null;
  selection = null;
  clearDrag();
  $('confetti').replaceChildren();
  $('tableau').replaceChildren();
  $('top-piles').replaceChildren();
  $('win').hidden = true;
  document.body.classList.add('at-home');
  $('home').hidden = false;
  $('home-error').textContent = '';
  const resumable = saved && !saved.error;
  $('home-title').textContent = saved?.error ? 'Saved game unavailable'
      : resumable ? (exited ? 'Game saved' : `Resume ${saved.title}?`) : 'Game closed';
  $('home-detail').textContent = saved?.error || (resumable ? dealSummary(saved) : 'Start a fresh deal whenever you’re ready.');
  $('home-note').textContent = exited && !appWindow ? 'You can safely close this tab.'
      : resumable ? 'Continue with your undo history or start a fresh deal.' : '';
  $('resume').hidden = !resumable;
  $('fresh').classList.toggle('primary', !resumable);
  $(resumable ? 'resume' : 'fresh').focus();
}

function requestExit() {
  if (busy || $('exit-dialog').open) return;
  if ($('blocked-dialog').open) $('blocked-dialog').close();
  if (!state) { if (appWindow) appWindow.destroy(); return; }
  if (state.won) { exitGame(false); return; }
  clearDrag();
  $('exit-detail').textContent = dealSummary(state);
  $('exit-note').textContent = 'Save to continue this deal next time.' +
    (state.active ? ' Exiting without saving counts as an abandonment.' : '');
  $('exit-error').textContent = '';
  $('exit-dialog').showModal();
}

async function exitGame(save) {
  if (busy || !state) return;
  busy = true;
  const dialog = $('exit-dialog');
  const buttons = dialog.querySelectorAll('button');
  buttons.forEach(button => { button.disabled = true; });
  try {
    const checkpoint = await invoke(save ? 'save_exit' : 'exit');
    if (dialog.open) dialog.close();
    showHome(checkpoint, true);
    if (appWindow) await appWindow.destroy();
  } catch (error) {
    const reason = String(error.message || error);
    const message = reason === 'unknown command' ? 'Restart the preview server to enable Exit and saved games.' : reason;
    if (dialog.open) $('exit-error').textContent = message;
    else if (!state) $('home-error').textContent = message;
    else say(message);
  } finally {
    busy = false;
    buttons.forEach(button => { button.disabled = false; });
  }
}

$('exit-dialog').addEventListener('cancel', event => { if (busy) event.preventDefault(); });
$('exit').addEventListener('click', requestExit);
$('save-exit').addEventListener('click', () => exitGame(true));
$('discard-exit').addEventListener('click', () => exitGame(false));
$('resume').addEventListener('click', () => command('resume'));
$('fresh').addEventListener('click', () => {
  if (busy) return;
  const warning = 'Discard the saved game and start fresh?' +
    (saved?.active ? ' The saved attempt will count as abandoned.' : '');
  if (saved && !confirm(warning)) return;
  $('play-area').scrollTo(0,0);
  command('new_game', {game_id:lastMode || $('game-select').options[0].value, discard_saved:!!saved});
});

function newDeal() {
  if (busy) {
    if (state) $('game-select').value = state.game_id;
    return;
  }
  if (state && state.active && !state.won && !confirm('Start a new deal? This attempt will be recorded as abandoned.')) {
    $('game-select').value = state.game_id; return;
  }
  clearDrag(); $('play-area').scrollTo(0,0); command('new_game',{game_id:$('game-select').value});
}
$('game-select').addEventListener('change',newDeal);
$('blocked-undo').addEventListener('click', () => {
  $('blocked-dialog').close();
  command('undo');
});
$('blocked-new').addEventListener('click', () => {
  $('blocked-dialog').close();
  newDeal();
});
$('new-game').addEventListener('click',newDeal);
$('undo').addEventListener('click',()=>command('undo'));
window.addEventListener('keydown',event=>{
  if (!state || document.querySelector('dialog[open]')) return;
  if ((event.ctrlKey || event.metaKey) && event.key==='z') { event.preventDefault(); command('undo'); }
  if (event.key==='Escape') {
    clearDrag();
    if (selection) { selection = null; render(); say(promptForMove()); }
  }
});
new ResizeObserver(()=>{ if (state && !drag) render(); }).observe($('play-area'));
setInterval(()=>{ if (state && !state.won) $('elapsed').textContent = time(state.elapsed+(performance.now()-loadedAt)/1000); },1000);

function statsCard(title, data) {
  const card = document.createElement('section'); card.className='stat-card';
  const heading = document.createElement('h3'); heading.textContent=title;
  const rate = document.createElement('strong'); rate.textContent=data.win_percent.toFixed(1)+'%';
  const list = document.createElement('dl');
  for (const [label,value] of [
    ['Played',data.played],['Won',data.won],['Abandoned',data.abandoned],
    ['Current streak',data.current_streak],['Longest streak',data.longest_streak],
    ['Best time',data.best_seconds===null?'—':time(data.best_seconds)],
    ['Fewest moves',data.best_moves??'—'],['Total time',time(data.total_seconds)]
  ]) {
    const dt=document.createElement('dt'),dd=document.createElement('dd');
    dt.textContent=label;dd.textContent=value;list.append(dt,dd);
  }
  card.append(heading,rate,list);return card;
}
$('rules').addEventListener('click', () => {
  if (!state) return;
  $('rules-title').textContent = state.title;
  $('rules-text').textContent = state.description || 'Build the four suit foundations from ace to king.';
  $('rules-dialog').showModal();
});
$('statistics').addEventListener('click',async()=>{
  try {
    const data=await invoke('stats');
    const container=$('stats-content');
    container.replaceChildren(statsCard('All games',data.overall),...data.games.map(g=>statsCard(g.title,g.summary)));
    $('stats-dialog').showModal();
  } catch(error) { say(String(error.message||error)); }
});
$('appearance').addEventListener('click',()=>$('appearance-dialog').showModal());
document.querySelectorAll('[data-close]').forEach(button=>button.addEventListener('click',()=>$(button.dataset.close).close()));
$('card-size').addEventListener('change',render);
function cardName(filename) {
  const match=filename.match(/^(10|[2-9TJQKA])([shdc])\.(png|jpe?g|webp)$/i);
  return match ? (match[1]==='10'?'T':match[1].toUpperCase())+match[2].toLowerCase() : null;
}
$('face-files').addEventListener('change',event=>{
  for(const file of event.target.files) {
    const code=cardName(file.name); if(!code)continue;
    if(customFaces.has(code))URL.revokeObjectURL(customFaces.get(code));
    customFaces.set(code,URL.createObjectURL(file));
  }
  say(customFaces.size+' custom faces selected.');render();
});
$('back-file').addEventListener('change',event=>{
  const file=event.target.files[0];if(!file)return;
  if(customBack)URL.revokeObjectURL(customBack);
  customBack=URL.createObjectURL(file);render();
});
$('reset-art').addEventListener('click',()=>{
  for(const url of customFaces.values())URL.revokeObjectURL(url);
  customFaces.clear();if(customBack)URL.revokeObjectURL(customBack);customBack=null;
  $('face-files').value='';$('back-file').value='';render();say('Classic artwork restored.');
});

try {
  if (appWindow) {
    await appWindow.onCloseRequested(event => {
      event.preventDefault();
      requestExit();
    });
  }
  const games = await invoke('games');
  for(const game of games) {
    const option=document.createElement('option');
    option.value=game.id;option.textContent=game.title;$('game-select').append(option);
  }
  // Reloading a local preview must not abandon the single running session.
  let current;
  try { current = await invoke('state'); }
  catch (error) {
    if (String(error.message || error) !== 'start a game first') throw error;
  }
  if (current) {
    setState(current);
    say(promptForMove());
  } else {
    let checkpoint;
    try { checkpoint = await invoke('checkpoint'); }
    catch (error) {
      // A still-running older preview can play its existing modes.
      if (String(error.message || error) !== 'unknown command') throw error;
    }
    if (checkpoint) showHome(checkpoint, false);
    else await command('new_game',{game_id:games[0].id});
  }
} catch(error) { say('Could not start SoloDeck: '+String(error.message||error)); }
