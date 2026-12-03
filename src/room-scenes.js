// Show the room's still immediately. Only the most visible window needs a video decoder.
export function initRoomScenes() {
  const elements = [...document.querySelectorAll('[data-room-scene]')];
  if (!elements.length || !window.IntersectionObserver) return;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const rooms = elements.map(element => ({
    element, video: element.querySelector('video'), button: element.querySelector('button'),
    ratio: 0, preference: null, requested: false,
  }));
  let active = null;

  function updateButton(room) {
    const playing = !room.video.paused && !room.video.ended;
    room.element.classList.toggle('playing', playing);
    const label = (playing ? '暫停' : '播放') + room.element.dataset.roomTitle + '窗景';
    room.button.setAttribute('aria-label', label);
    room.button.title = label;
  }

  function play(room) {
    if (room.requested) return;
    room.requested = true;
    room.element.classList.add('has-frame');
    if (!room.video.poster) room.video.poster = room.element.querySelector('img').currentSrc || room.element.querySelector('img').src;
    if (!room.video.src) room.video.src = room.video.dataset.src;
    room.video.muted = true;
    room.video.play().catch(error => {
      // A scroll may already have paused this request. Safari also allows tap-to-play
      // when Low Power Mode declines muted autoplay.
      if (error.name === 'AbortError') return;
      room.requested = false;
      room.preference = false;
      updateButton(room);
    });
  }

  function sync() {
    const visit = document.querySelector('#room-visit[open]');
    const visibleRoom = visit ? null : active;
    const automatic = !reduced.matches && !navigator.connection?.saveData;
    if(visit){const selected=rooms.find(r=>r.element.dataset.roomScene===visit.dataset.room);
      visit.dataset.animate=String(selected?.preference ?? automatic);}
    for (const room of rooms) {
      if (room === visibleRoom && !document.hidden && (room.preference ?? automatic)) {
        play(room);
      } else if (room.requested || !room.video.paused) {
        room.requested = false;
        room.video.pause();
      }
    }
  }

  let frame = 0, pickedByTap = null, pickedAtY = 0;
  function selectVisible() {
    frame = 0;
    const height = document.documentElement.clientHeight;
    let best = null, nearest = Infinity;
    for (const room of rooms) {
      if (!room.ratio) continue;
      const box = room.element.getBoundingClientRect();
      const fraction = (Math.min(box.bottom, height) - Math.max(box.top, 0)) / box.height;
      if (fraction < .35) continue;
      if (room === pickedByTap && Math.abs(scrollY - pickedAtY) < 48) {
        best = room;
        break;
      }
      const distance = Math.abs((box.top + box.bottom - height) / 2);
      if (distance < nearest) { nearest = distance; best = room; }
    }
    active = best;
    sync();
  }
  function requestSelection() {
    if (!frame) frame = requestAnimationFrame(selectVisible);
  }
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      const room = rooms.find(r => r.element === entry.target);
      room.ratio = entry.intersectionRatio;
    }
    requestSelection();
  }, { threshold: [0, .35, .75, 1] });
  addEventListener('scroll', () => {
    if (active || rooms.some(room => room.ratio > 0)) requestSelection();
  }, { passive: true });

  for (const room of rooms) {
    room.button.hidden = false;
    room.video.addEventListener('playing', () => updateButton(room));
    room.video.addEventListener('pause', () => {
      if (room.video.paused) room.requested = false;
      updateButton(room);
    });
    let playOnTap = null;
    room.button.addEventListener('pointerdown', () => {
      // Keep the action shown under the finger if Safari scrolls the focused
      // control into view and visibility changes before the click arrives.
      playOnTap = !room.element.classList.contains('playing');
      room.button.focus({ preventScroll: true });
    });
    room.button.addEventListener('pointercancel', () => { playOnTap = null; });
    room.button.addEventListener('click', event => {
      room.preference = (event.detail && playOnTap !== null) ? playOnTap : !room.element.classList.contains('playing');
      playOnTap = null;
      if (room.preference) room.requested = false;
      active = pickedByTap = room;
      pickedAtY = scrollY;
      sync();
    });
    observer.observe(room.element);
  }
  document.addEventListener('roomvisit', sync);
  document.addEventListener('visibilitychange', sync);
  reduced.addEventListener('change', () => {
    for (const room of rooms) room.preference = null;
    sync();
  });
}
