import { initRoomScenes } from './room-scenes.js';

initRoomScenes();
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

const mqReduce = matchMedia('(prefers-reduced-motion: reduce)');
document.documentElement.classList.add('js');

const narrowRooms = matchMedia('(max-width: 760px)');
function setRoomDetails() {
  for (const details of $$('.room-details')) details.open = !narrowRooms.matches;
}
setRoomDetails();
narrowRooms.addEventListener('change', setRoomDetails);

const photoLink = $('#boat-photos-open');
const photoDialog = $('#boat-photos');
if (photoLink && typeof photoDialog?.showModal === 'function') {
  photoLink.setAttribute('aria-haspopup', 'dialog');
  photoLink.addEventListener('click', async event => {
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    try {
      const { openPhotos } = await import('./boat-photos.js');
      openPhotos();
    } catch {
      location.assign(photoLink.href);
    }
  });
}

/* ---------- 可替換內容 ---------- */
const SITE = window.SITE || {};
const slot = (name, value) => {
  if (!value || !String(value).trim()) return;
  for (const el of $$(`[data-slot="${name}"]`)) { el.textContent = value; el.removeAttribute('data-short'); }
};
slot('brand', SITE.brand); slot('headline', SITE.headline); slot('cta', SITE.cta);
if (SITE.brand && SITE.brand.trim()) {
  document.title = `${SITE.brand}｜京都石渠畔的旅館`;
  for (const el of $$('[data-sample-only]')) el.remove(); // 示例的羅馬字副標不套到別的品牌上
}
// 窄螢幕頂欄用短標籤（僅在使用示例文案時）
const pill = $('.pill');
const pillFull = pill.textContent;
const mqNarrow = matchMedia('(max-width: 760px)');
const syncPill = () => { if (pill.dataset.short) pill.textContent = mqNarrow.matches ? pill.dataset.short : pillFull; };
mqNarrow.addEventListener('change', syncPill); syncPill();
const bar = $('#bar');
const syncBar = () => bar.classList.toggle('solid', scrollY > 40);
addEventListener('scroll', syncBar, { passive: true });
syncBar();

/* ---------- 進場 ---------- */
// 章節標題一行一行浮上來；同一排的卡片依序進場
for (const h of $$('.section-head h2, .reserve h2, .boat-card h2')) {
  h.innerHTML = h.innerHTML.split(/<br\s*\/?>/i).map((t, i) => `<span class="ln" style="--i:${i}">${t.trim()}</span>`).join(''); h.classList.add('lines');
}
for (const el of $$('.reveal')) el.style.setProperty('--i', [...el.parentElement.children].filter((c) => c.classList.contains('reveal')).indexOf(el));
if ('IntersectionObserver' in window && !mqReduce.matches) {
  const io = new IntersectionObserver((es) => { for (const e of es) if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }, { rootMargin: '0px 0px -8% 0px' });
  $$('.reveal, .lines').forEach((el) => io.observe(el));
} else $$('.reveal, .lines').forEach((el) => el.classList.add('in'));

/* ---------- 預約 ---------- */
const ROOMS = {
  funami: { name: '舟見 Funami', price: 52000, max: 2 },
  hokage: { name: '灯影 Hokage', price: 44000, max: 2 },
  ishine: { name: '石音 Ishine', price: 38000, max: 2 },
  asamoya: { name: '朝靄 Asamoya', price: 68000, max: 4 },
};
const EXTRA = 14000;
const form = $('#form'), done = $('#done'), total = $('#total');
const f = { room: $('#f-room'), date: $('#f-date'), nights: $('#f-nights'), guests: $('#f-guests'), name: $('#f-name'), mail: $('#f-mail'), note: $('#f-note') };
const yen = (n) => '¥' + n.toLocaleString('en-US');
const innCalendar = new Intl.DateTimeFormat('en', {
  timeZone: 'Asia/Tokyo', calendar: 'iso8601', numberingSystem: 'latn',
  year: 'numeric', month: '2-digit', day: '2-digit',
});
function refreshArrivalLimit() {
  const fields = Object.fromEntries(innCalendar.formatToParts(new Date()).map(({ type, value }) => [type, value]));
  f.date.min = `${fields.year}-${fields.month}-${fields.day}`;
}
function addNights(day, nights) {
  const [year, month, dateOfMonth] = day.split('-').map(Number);
  const date = new Date(0);
  date.setUTCFullYear(year, month - 1, dateOfMonth + nights);
  return `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, '0')}-${String(date.getUTCDate()).padStart(2, '0')}`;
}
refreshArrivalLimit();
f.date.value = addNights(f.date.min, 14);
f.date.addEventListener('focus', refreshArrivalLimit);
window.addEventListener('pageshow', refreshArrivalLimit);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) refreshArrivalLimit();
});

function quote() {
  const r = ROOMS[f.room.value], nights = +f.nights.value, guests = +f.guests.value;
  return { r, nights, guests, sum: (r.price + Math.max(0, guests - 2) * EXTRA) * nights };
}
function setErr(input, id, msg) {
  $('#' + id).textContent = msg || '';
  if (msg) input.setAttribute('aria-invalid', 'true'); else input.removeAttribute('aria-invalid');
  return !msg;
}
function checkGuests() {
  const { r, guests } = quote();
  return setErr(f.guests, 'e-guests', guests > r.max ? `「${r.name}」至多 ${r.max} 位；3 位以上請選「朝靄」。` : '');
}
function renderTotal() {
  const { r, nights, guests, sum } = quote();
  total.innerHTML = '';
  total.append(`${r.name} · ${nights} 晚 · ${guests} 位（含早晚餐）`);
  const b = document.createElement('b'); b.textContent = yen(sum); total.append(b);
}
for (const el of [f.room, f.nights, f.guests]) el.addEventListener('change', () => { checkGuests(); renderTotal(); });
renderTotal();

// 客房卡片的入口：帶著房型落到表單
for (const a of $$('[data-room]')) a.addEventListener('click', () => {
  f.room.value = a.dataset.room;
  if (!done.hidden) showForm();
  checkGuests(); renderTotal();
});

function validate() {
  refreshArrivalLimit();
  const okDate = setErr(f.date, 'e-date', !f.date.value ? '請選擇入住日。' : f.date.validity.rangeUnderflow ? '入住日不能早於京都今天的日期。' : '');
  const okGuests = checkGuests();
  const okName = setErr(f.name, 'e-name', f.name.value.trim() ? '' : '請填寫姓名。');
  const okMail = setErr(f.mail, 'e-mail', !f.mail.value.trim() ? '請填寫 Email。' : /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(f.mail.value.trim()) ? '' : 'Email 格式看起來不對，例如 name@example.com。');
  const first = [[okDate, f.date], [okGuests, f.guests], [okName, f.name], [okMail, f.mail]].find(([ok]) => !ok);
  if (first) first[1].focus();
  return !first;
}
for (const [el, id] of [[f.date, 'e-date'], [f.name, 'e-name'], [f.mail, 'e-mail']]) el.addEventListener('input', () => { if (el.hasAttribute('aria-invalid')) setErr(el, id, ''); });

form.addEventListener('submit', (e) => {
  e.preventDefault();
  if (!validate()) return;
  const { r, nights, guests, sum } = quote();
  const departure = addNights(f.date.value, nights);
  const rows = [
    ['編號', 'KF-' + Math.random().toString(36).slice(2, 6).toUpperCase()],
    ['房型', r.name],
    ['日期', `${f.date.value} → ${departure}（${nights} 晚）`],
    ['人數', `${guests} 位`],
    ['姓名', f.name.value.trim()],
    ['Email', f.mail.value.trim()],
    ['合計', yen(sum) + '（含早晚餐）'],
  ];
  if (f.note.value.trim()) rows.push(['備註', f.note.value.trim()]);
  const dl = $('#done-list'); dl.innerHTML = '';
  for (const [k, v] of rows) {
    const d = document.createElement('div'), dt = document.createElement('dt'), dd = document.createElement('dd');
    dt.textContent = k; dd.textContent = v; d.append(dt, dd); dl.append(d);
  }
  form.hidden = true; done.hidden = false; done.focus({ preventScroll: true });
  done.scrollIntoView({ block: 'nearest', behavior: mqReduce.matches ? 'auto' : 'smooth' });
});
function showForm() { done.hidden = true; form.hidden = false; }
$('#edit').addEventListener('click', () => { showForm(); f.room.focus(); });

form.querySelector('[type=submit]').disabled = false;
