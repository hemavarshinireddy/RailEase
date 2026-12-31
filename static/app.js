const $ = id => document.getElementById(id);
document.querySelectorAll('[data-tab]').forEach(t => t.onclick = () => {
  document.querySelectorAll('[data-tab]').forEach(x => x.classList.toggle('on', x === t));
  document.querySelectorAll('[data-pane]').forEach(p => p.hidden = p.dataset.pane !== t.dataset.tab);
});
const form = $('booking');
if (form) {
  const update = () => {
    const seats = [...form.querySelectorAll('input[name=seat]:checked')].map(i => i.value);
    const box = $('people');
    box.querySelectorAll('[data-s]').forEach(d => seats.includes(d.dataset.s) || d.remove());
    seats.forEach(s => {
      if (!box.querySelector(`[data-s="${s}"]`)) box.insertAdjacentHTML('beforeend',
        `<div class="card row" data-s="${s}"><b>Seat ${s}</b><input name="name_${s}" placeholder="Full name" minlength="2" maxlength="80" required>
        <input name="age_${s}" type="number" min="0" max="120" placeholder="Age" required>
        <select name="gender_${s}" required><option value="">Gender</option><option>Female</option><option>Male</option><option>Other</option></select></div>`);
    });
    $('total').textContent = seats.length ? `Seats ${seats.join(', ')} · Total ₹${[...form.querySelectorAll('input[name=seat]:checked')].reduce((n, i) => n + Number(i.dataset.fare), 0).toFixed(2)}` : 'No seats selected';
    const need = Number(form.dataset.count);
    $('go').disabled = !seats.length || seats.length > 6 || (need && seats.length !== need);
    if (seats.length > 6) $('total').textContent = 'Please choose at most 6 seats';
  };
  form.addEventListener('change', e => { if (e.target.name !== 'seat') return; const max = Number(form.dataset.count) || 6; if (e.target.checked && form.querySelectorAll('input[name=seat]:checked').length > max) e.target.checked = false; update(); });
  update();
}
const timer = $('timer');
if (timer) {
  const end = Date.now() + timer.dataset.left * 1000;
  const tick = () => {
    const s = Math.max(0, Math.round((end - Date.now()) / 1000));
    timer.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
    if (!s) { clearInterval(id); location.reload(); }
  };
  const id = setInterval(tick, 1000); tick();
}
