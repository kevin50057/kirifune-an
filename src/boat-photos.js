const dialog = document.getElementById('boat-photos');
const frame = dialog.querySelector('.photo-frame');
let image = frame.querySelector('img');
const status = dialog.querySelector('.photo-status');
const zoomButton = document.getElementById('photo-zoom');
const choices = [...dialog.querySelectorAll('[data-photo]')];
const base = new URL('../assets/plates/', import.meta.url);
const descriptions = {
  boat: '從河面望向停靠的屋形船，可見船篷、提燈、船板與繫纜。',
  water: '船尾、繫船樁與石岸映在晨霧中的水面。'
};
let catalog, previewCatalog, selected, zoomed, pointerStart, ticket = 0;

function preload(url) {
  return new Promise((resolve, reject) => {
    const next = new Image();
    next.decoding = 'async';
    next.onload = () => resolve(next);
    next.onerror = reject;
    next.src = url;
  });
}

function setZoom(value, point) {
  zoomed = value;
  frame.classList.toggle('zoomed', value);
  zoomButton.setAttribute('aria-pressed', String(value));
  zoomButton.textContent = value ? '還原' : '放大';
  if (value && point) {
    frame.scrollLeft = point.x * image.clientWidth - point.frameX;
    frame.scrollTop = point.y * image.clientHeight - point.frameY;
  } else {
    frame.scrollLeft = value ? (frame.scrollWidth - frame.clientWidth) * 0.72 : 0;
    frame.scrollTop = value ? (frame.scrollHeight - frame.clientHeight) * (selected === 'water' ? 0.33 : 0.65) : 0;
  }
}

async function showPhoto(name, enlarging = false) {
  const request = ++ticket;
  if (!enlarging) {
    pointerStart = null;
    selected = name;
    setZoom(false);
    for (const button of choices) button.setAttribute('aria-pressed', String(button.dataset.photo === name));
    status.textContent = '載入近照中…';
    zoomButton.disabled = true;
  }
  const data = await (enlarging ? catalog : previewCatalog);
  if (request !== ticket) return;
  const record = data?.stations?.[name];
  const filename = 'desk-' + name + '.jpg';
  const original = new URL(filename, base).href;
  const highRes = enlarging && record?.bundle && !record.screenOnly && frame.clientWidth * 2.3 * devicePixelRatio > 1728;
  const path = record?.bundle ? record.bundle + (highRes ? '/full/' : '/') + filename : filename;
  let url = new URL(path, base).href;
  if (enlarging && (image.src === url || (!highRes && image.src === original))) return;
  try {
    let loaded;
    try {
      loaded = await preload(url);
    } catch (error) {
      if (request !== ticket || enlarging || url === original) throw error;
      url = original;
      loaded = await preload(url);
    }
    if (request !== ticket) return;
    loaded.alt = descriptions[name];
    loaded.draggable = false;
    const left = frame.scrollLeft, top = frame.scrollTop;
    frame.replaceChildren(loaded);
    image = loaded;
    if (enlarging) { frame.scrollLeft = left; frame.scrollTop = top; }
    status.textContent = '';
    zoomButton.disabled = false;
  } catch {
    if (request !== ticket || enlarging) return;
    image.hidden = true;
    status.textContent = '近照尚未載入。點選下方照片名稱可再試一次。';
  }
}

export function openPhotos() {
  if (dialog.open) return;
  dialog.showModal();
  image.hidden = true;
  catalog = fetch(new URL('plates-desk.json', base)).then(r => r.ok ? r.json() : null).catch(() => null);
  // Both photographs have native-size standalone copies. A stalled manifest
  // should only defer a higher-resolution zoom, not the first visible image.
  previewCatalog = new Promise(resolve => {
    const timer = setTimeout(() => resolve(null), 300);
    catalog.then(data => {
      clearTimeout(timer);
      resolve(data);
    });
  });
  showPhoto('boat');
}

for (const button of choices) button.addEventListener('click', () => showPhoto(button.dataset.photo));
function toggleZoom(point) {
  setZoom(!zoomed, point);
  if (zoomed) showPhoto(selected, true);
  else ++ticket;
}
zoomButton.addEventListener('click', () => toggleZoom());
frame.addEventListener('pointerdown', e => {
  pointerStart = null;
  if (!e.isPrimary || e.button !== 0 || e.target !== image || zoomButton.disabled) return;
  pointerStart = {id: e.pointerId, x: e.clientX, y: e.clientY, left: frame.scrollLeft, top: frame.scrollTop, moved: false};
  if (zoomed && e.pointerType === 'mouse') frame.setPointerCapture(e.pointerId);
});
frame.addEventListener('pointermove', e => {
  const start = pointerStart;
  if (e.pointerId !== start?.id) return;
  const dx = e.clientX - start.x, dy = e.clientY - start.y;
  if (Math.hypot(dx, dy) > 6) start.moved = true;
  if (start.moved && zoomed && e.pointerType === 'mouse') {
    frame.scrollLeft = start.left - dx;
    frame.scrollTop = start.top - dy;
  }
});
frame.addEventListener('pointercancel', () => { pointerStart = null; });
frame.addEventListener('pointerup', e => {
  const start = pointerStart;
  pointerStart = null;
  if (e.pointerId !== start?.id || start.moved || zoomButton.disabled ||
      Math.hypot(e.clientX - start.x, e.clientY - start.y) > 6) return;
  if (zoomed) { toggleZoom(); return; }
  // The preview uses object-fit: contain, so a short landscape viewport may have side margins.
  const bounds = image.getBoundingClientRect(), area = frame.getBoundingClientRect();
  const scale = Math.min(bounds.width / image.naturalWidth, bounds.height / image.naturalHeight);
  const w = image.naturalWidth * scale, h = image.naturalHeight * scale;
  const x = (e.clientX - bounds.left - (bounds.width - w) / 2) / w;
  const y = (e.clientY - bounds.top - (bounds.height - h) / 2) / h;
  if (x >= 0 && x <= 1 && y >= 0 && y <= 1)
    toggleZoom({x, y, frameX: e.clientX - area.left, frameY: e.clientY - area.top});
});
dialog.addEventListener('close', () => {
  if (dialog.open) return;
  ++ticket;
  pointerStart = null;
  image.removeAttribute('src');
  image.alt = '';
  image.hidden = true;
  zoomButton.disabled = true;
  status.textContent = '';
  setZoom(false);
  document.getElementById('boat-photos-open').focus({ preventScroll: true });
});
dialog.addEventListener('click', event => {
  if (event.target !== dialog) return;
  const r = dialog.getBoundingClientRect();
  if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) dialog.close();
});
