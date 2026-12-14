(function () {
  const shell = document.querySelector('[data-realtime-role]');
  if (!shell) return;

  const page = shell.dataset.realtimePage;
  const role = shell.dataset.realtimeRole;
  const pages = {
    student: new Set(['student_dashboard', 'my_requests', 'request_detail', 'payments']),
    registrar: new Set(['registrar_dashboard', 'queue', 'review', 'release_desk', 'registrar_payments']),
  };
  if (!pages[role] || !pages[role].has(page)) return;

  const detailPages = new Set(['request_detail', 'review']);
  const currentRef = shell.dataset.realtimeRef;
  const topbar = document.querySelector('.topbar');
  const userMenu = document.querySelector('.usermenu');
  const badge = document.createElement('span');
  badge.className = 'realtime-indicator is-connecting';
  badge.setAttribute('role', 'status');
  const badgeDot = document.createElement('span');
  badgeDot.className = 'realtime-indicator-dot';
  const badgeLabel = document.createElement('span');
  badgeLabel.className = 'realtime-indicator-label';
  badgeLabel.textContent = 'Connecting';
  badge.append(badgeDot, badgeLabel);
  if (topbar && userMenu) topbar.insertBefore(badge, userMenu);

  const toast = document.createElement('div');
  toast.className = 'realtime-toast';
  toast.setAttribute('role', 'status');
  toast.setAttribute('aria-live', 'polite');
  const toastText = document.createElement('span');
  const refresh = document.createElement('button');
  refresh.className = 'realtime-refresh';
  refresh.type = 'button';
  refresh.textContent = 'Refresh';
  refresh.hidden = true;
  toast.append(toastText, refresh);
  document.body.appendChild(toast);
  refresh.addEventListener('click', () => window.location.reload());

  let hasUnsavedChanges = false;
  document.querySelectorAll('form').forEach(form => {
    form.addEventListener('input', () => { hasUnsavedChanges = true; });
    form.addEventListener('change', () => { hasUnsavedChanges = true; });
  });

  let socket;
  let reconnectDelay = 1000;
  let reconnectTimer;
  let reloadTimer;

  const setConnection = (state, label) => {
    badge.className = `realtime-indicator is-${state}`;
    badgeLabel.textContent = label;
  };

  const showUpdate = message => {
    toastText.textContent = message;
    toast.classList.add('is-visible');
    refresh.hidden = !hasUnsavedChanges;
    if (hasUnsavedChanges) return;

    window.clearTimeout(reloadTimer);
    reloadTimer = window.setTimeout(() => window.location.reload(), 900);
  };

  const connect = () => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    socket = new WebSocket(`${protocol}//${window.location.host}/ws/portal/updates/`);
    setConnection('connecting', 'Connecting');

    socket.addEventListener('open', () => {
      reconnectDelay = 1000;
      setConnection('connected', 'Live updates');
    });

    socket.addEventListener('message', event => {
      let update;
      try {
        update = JSON.parse(event.data);
      } catch {
        return;
      }
      if (update.event !== 'request.updated') return;
      if (detailPages.has(page) && update.ref !== currentRef) return;
      showUpdate(`Request ${update.ref} changed to ${update.status}.`);
    });

    socket.addEventListener('close', event => {
      if (event.code === 4401 || event.code === 4403) {
        setConnection('offline', 'Sign in again');
        return;
      }
      setConnection('reconnecting', 'Reconnecting');
      window.clearTimeout(reconnectTimer);
      reconnectTimer = window.setTimeout(connect, reconnectDelay);
      reconnectDelay = Math.min(reconnectDelay * 2, 30000);
    });

    socket.addEventListener('error', () => socket.close());
  };

  connect();
})();
