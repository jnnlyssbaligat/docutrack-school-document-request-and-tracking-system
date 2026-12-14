/* Small vanilla-JS helpers. No framework needed. */
(function () {
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const esc = t => String(t).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const MAX = 5 * 1024 * 1024, OK_EXT = /\.(pdf|jpe?g|png)$/i;

  // sidebar toggle (phones)
  const mb = $('.menu-btn'), sb = $('.sidebar');
  if (mb && sb) mb.addEventListener('click', () => sb.classList.toggle('open'));

  // user dropdown
  $$('[data-dropdown]').forEach(btn => {
    const dd = $(btn.dataset.dropdown);
    btn.addEventListener('click', e => { e.stopPropagation(); dd.classList.toggle('open'); });
    document.addEventListener('click', () => dd.classList.remove('open'));
  });

  // modals: data-open="#id"  data-close
  $$('[data-open]').forEach(b => b.addEventListener('click', () => { const m = $(b.dataset.open); if (m) m.classList.add('open'); }));
  $$('.modal-bg').forEach(m => m.addEventListener('click', e => { if (e.target === m || e.target.closest('[data-close]')) m.classList.remove('open'); }));
  document.addEventListener('keydown', e => { if (e.key === 'Escape') $$('.modal-bg.open').forEach(m => m.classList.remove('open')); });

  // back link: go to the page the person came from, otherwise follow the link
  $$('[data-back]').forEach(a => a.addEventListener('click', e => {
    if (history.length > 1 && document.referrer && new URL(document.referrer).origin === location.origin) { e.preventDefault(); history.back(); }
  }));

  // show / hide password (eye icon)
  $$('[data-eye]').forEach(b => b.addEventListener('click', () => {
    const i = b.parentElement.querySelector('input'), show = i.type === 'password';
    i.type = show ? 'text' : 'password';
    $('.on', b).hidden = show; $('.off', b).hidden = !show;
    b.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
  }));

  // tabs that filter table rows: <div data-tabs="#tableId"> <button data-filter="Pending">
  $$('[data-tabs]').forEach(box => {
    const rows = $$(box.dataset.tabs + ' tbody tr[data-status]');
    const apply = () => {
      const active = $('button.active', box), f = active ? active.dataset.filter : 'all';
      const q = ($('#search') && $('#search').value.toLowerCase()) || '';
      const doc = ($('#filterDoc') && $('#filterDoc').value) || '';
      rows.forEach(r => {
        const okStatus = f === 'all' || (f === 'active' ? !['Released', 'Cancelled'].includes(r.dataset.status) : r.dataset.status === f);
        const okQ = !q || r.textContent.toLowerCase().includes(q);
        const okDoc = !doc || r.dataset.doc === doc;
        r.style.display = okStatus && okQ && okDoc ? '' : 'none';
      });
      const empty = $('#emptyRow'); if (empty) empty.style.display = rows.some(r => r.style.display !== 'none') ? 'none' : '';
    };
    $$('button', box).forEach(b => b.addEventListener('click', () => { $$('button', box).forEach(x => x.classList.remove('active')); b.classList.add('active'); apply(); }));
    ['#search', '#filterDoc'].forEach(s => { const el = $(s); if (el) el.addEventListener('input', apply); });
  });

  // file inputs: show the chosen file name, or an error when it is not allowed
  const checkFile = f => !f ? '' : !OK_EXT.test(f.name) ? 'Only PDF, JPG or PNG files are accepted.' : f.size > MAX ? 'Each file must be 5 MB or smaller.' : '';
  const bindFile = inp => inp.addEventListener('change', () => {
    const f = inp.files[0], err = checkFile(f);
    const n = $('#' + inp.dataset.fn), e = $('#' + inp.dataset.fe);
    if (err) inp.value = '';
    if (n) n.textContent = !err && f ? '✓ ' + f.name : '';
    if (e) e.textContent = err;
  });
  $$('input[type=file][data-fn]').forEach(bindFile);

  // new request wizard
  const wiz = $('[data-wizard]');
  if (wiz) {
    const DOCS = {}; JSON.parse($('#docs-data').textContent).forEach(d => DOCS[d.id] = d);
    const SIMILAR = JSON.parse($('#similar-data').textContent);
    const steps = $$('.wizard-step', wiz), bars = $$('.steps div', wiz), form = $('#req-form');
    let i = 0;
    const money = n => 'PHP ' + Number(n).toFixed(2);
    const chosen = () => { const s = $('input[name=doc]:checked'); return s ? DOCS[s.value] : null; };
    const fileInputs = () => $$('#req-list input[type=file]');
    const show = (n, scroll) => {
      i = n;
      steps.forEach((s, k) => s.classList.toggle('active', k === n));
      bars.forEach((b, k) => { b.classList.toggle('active', k === n); b.classList.toggle('done', k < n); });
      if (scroll !== false) window.scrollTo({ top: 0, behavior: 'smooth' });
      if (n === steps.length - 1) fillReview();
    };
    const fillReview = () => {
      const d = chosen(), exp = $('#expedited').checked;
      $('#rv-doc').textContent = d ? d.name : '-';
      $('#rv-purpose').textContent = $('#purpose').value || '-';
      $('#rv-exp').textContent = exp ? 'Yes (extra fee applies)' : 'No';
      $('#rv-files').innerHTML = fileInputs().map(f => esc(f.files[0] ? f.files[0].name : '-')).join('<br>') || '-';
      $('#rv-fee').textContent = d ? money(d.fee + (exp ? d.expedited_fee : 0)) : '-';
    };
    $$('[data-next]', wiz).forEach(b => b.addEventListener('click', () => {
      if (i === 0 && !chosen()) { $('#doc-error').hidden = false; return; }
      if (i === 1 && !$('#purpose').value.trim()) { $('#purpose-error').hidden = false; $('#purpose').focus(); return; }
      if (i === 2) {
        const missing = fileInputs().some(f => !f.files[0]);
        $('#files-error').hidden = !missing;
        if (missing) return;
      }
      show(Math.min(i + 1, steps.length - 1));
    }));
    $$('[data-prev]', wiz).forEach(b => b.addEventListener('click', () => show(Math.max(i - 1, 0))));
    $('#purpose').addEventListener('input', () => { $('#purpose-error').hidden = true; });
    $$('input[name=doc]').forEach(r => r.addEventListener('change', () => {
      $$('.doc-option', wiz).forEach(o => o.classList.toggle('selected', o.contains(r) && r.checked));
      $('#doc-error').hidden = true;
      const d = DOCS[r.value]; if (!d) return;
      $('#req-list').innerHTML = d.requirements.map((t, k) =>
        `<div class="upload"><div><div class="name">${esc(t)}</div><div class="fname" id="fn${k}"></div><div class="ferr" id="fe${k}"></div></div>
         <label class="btn outline sm" for="f${k}">Choose file</label><input type="file" id="f${k}" name="req_${k}" data-fn="fn${k}" data-fe="fe${k}" accept=".pdf,.jpg,.jpeg,.png"></div>`).join('');
      fileInputs().forEach(f => { bindFile(f); f.addEventListener('change', () => { $('#files-error').hidden = true; }); });
      $('#fee-note').textContent = 'Fee: ' + money(d.fee) + '  |  Expedited adds ' + money(d.expedited_fee);
      $('#exp-fee').textContent = d.expedited_fee.toFixed(2);
    }));
    const pre = $('input[name=doc]:checked'); if (pre) pre.dispatchEvent(new Event('change'));
    // duplicate-request warning: shown when the requester already has an active request for the same document
    const dup = $('#dup-modal');
    $('#submit-btn').addEventListener('click', e => {
      const d = chosen(), s = d && SIMILAR[d.id];
      if (!form.reportValidity()) return;
      if (s && !form.dataset.confirmed) {
        e.preventDefault();
        $('#dup-info').textContent = `${s.ref} · ${s.doc} · filed ${s.filed} · ${s.status}`;
        dup.classList.add('open');
      }
    });
    $('#dup-continue').addEventListener('click', () => { form.dataset.confirmed = '1'; dup.classList.remove('open'); form.requestSubmit(); });
    form.addEventListener('submit', () => { const b = $('#submit-btn'); setTimeout(() => { b.disabled = true; b.textContent = 'Submitting...'; }, 0); });
    show(0, false);
  }

  // upload form on the "upload additional requirements" page
  $$('[data-uploadform]').forEach(f => f.addEventListener('submit', () => { const b = $('button[type=submit]', f); setTimeout(() => { b.disabled = true; b.textContent = 'Sending...'; }, 0); }));

  // payment method cards
  $$('[data-methods] .doc-option').forEach(o => o.addEventListener('click', () => {
    $$('[data-methods] .doc-option').forEach(x => x.classList.toggle('selected', x === o));
  }));

  // OTP boxes: move forward, backspace, paste a whole code
  $$('[data-otp]').forEach(box => {
    const ins = $$('input', box);
    ins.forEach((inp, k) => {
      inp.addEventListener('input', () => { inp.value = inp.value.replace(/\D/g, '').slice(-1); if (inp.value && ins[k + 1]) ins[k + 1].focus(); });
      inp.addEventListener('keydown', e => { if (e.key === 'Backspace' && !inp.value && ins[k - 1]) ins[k - 1].focus(); });
      inp.addEventListener('paste', e => {
        const t = (e.clipboardData.getData('text') || '').replace(/\D/g, '').slice(0, ins.length);
        if (!t) return; e.preventDefault();
        t.split('').forEach((c, j) => { ins[j].value = c; }); (ins[t.length] || ins[ins.length - 1]).focus();
      });
    });
  });

  // registrar: status modal (comment needed and requirement picker when asking for more)
  const sel = $('#newstatus');
  if (sel) {
    const sync = () => {
      const needs = sel.value === 'needs', fb = $('#flag-box');
      if (fb) fb.hidden = !needs;
      $('#cmt-req').hidden = !needs; $('#cmt').required = needs;
    };
    $$('[data-mode]').forEach(b => b.addEventListener('click', () => { sel.value = b.dataset.mode; sync(); }));
    sel.addEventListener('change', sync); sync();
  }

  // registrar: release desk needs the ID check ticked first
  const idc = $('#id-checked'), rb = $('#release-btn');
  if (idc && rb) idc.addEventListener('change', () => { rb.disabled = !idc.checked; });

  // print
  $$('[data-print]').forEach(b => b.addEventListener('click', () => window.print()));
})();
