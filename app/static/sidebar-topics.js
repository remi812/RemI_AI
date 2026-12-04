(() => {
  const panel = document.getElementById('sidebar-topics');
  const links = panel.querySelector('nav');
  panel.open = window.matchMedia('(min-width: 901px)').matches;
  let revision = 0;

  function clear() {
    revision++;
    panel.hidden = true;
    links.replaceChildren();
  }

  async function load() {
    const request = ++revision;
    try {
      const response = await fetch('/api/account/routes', {cache: 'no-store'});
      const routes = response.ok ? await response.json() : [];
      if (request !== revision) return;
      links.replaceChildren(...routes.map(route => {
        const link = document.createElement('a');
        link.className = 'nav-item';
        link.href = '/learn/' + encodeURIComponent(route.slug);
        link.textContent = route.title;
        return link;
      }));
      panel.hidden = routes.length === 0;
    } catch {
      if (request === revision) clear();
    }
  }

  // A restored tab must read the current session before showing personal links.
  window.addEventListener('pagehide', clear);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) clear();
    else load();
  });
  window.addEventListener('pageshow', load);
})();
