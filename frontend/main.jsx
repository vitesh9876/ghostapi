import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {inspectHar} from './har.js';
import './style.css';

const icons = {
  ghost: <><path d="M4 19V10a8 8 0 1 1 16 0v9l-4-3-4 3-4-3Z"/><path d="M9 10h.01M15 10h.01" strokeWidth="3" strokeLinecap="round"/></>,
  grid: <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
  upload: <><path d="M12 16V3m-5 5 5-5 5 5M4 16v4h16v-4"/></>,
  shield: <><path d="m12 22 3-2c4-3 6-5 6-10V5l-9-3-9 3v5c0 5 2 7 6 10Z"/><path d="m8 12 3 3 5-6"/></>,
  box: <><path d="m3 7 9-5 9 5v10l-9 5-9-5Zm0 0 9 5 9-5M12 12v10"/></>,
  arrow: <path d="M5 12h14m-6-6 6 6-6 6"/>,
  code: <path d="m8 5-6 7 6 7m8-14 6 7-6 7m-2-16-4 18"/>,
  check: <path d="m5 12 4 4L19 6"/>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  pulse: <path d="M2 12h5l3-7 4 14 3-7h5"/>,
};

function Icon({name, size = 18}) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round">{icons[name]}</svg>;
}

async function api(path, method = 'GET', options = {}) {
  const response = await fetch('/api/studio/' + path, {method, ...options});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Studio request failed.');
  return data;
}

function Metric({title, value, icon, tone}) {
  return <div className="metric panel"><div className={'metric-icon ' + tone}><Icon name={icon}/></div><div><div className="metric-value">{value}</div><div className="muted">{title}</div></div></div>;
}

function Health({row, mode, imported}) {
  const evidence = row.evidence?.[mode];
  const label = evidence?.passed ? 'Verified' : evidence ? 'Check failed' : imported ? 'Pending capture' : 'Pending';
  return <span className={'status ' + (evidence?.passed ? 'success' : evidence ? 'failure' : 'waiting')}><i/>{label}</span>;
}

function App() {
  const [rows, setRows] = useState([]);
  const [imported, setImported] = useState(false);
  const [activeId, setActiveId] = useState(null);
  const [mode, setMode] = useState('sandbox');
  const [message, setMessage] = useState('');
  const [fixture, setFixture] = useState(null);
  const [busy, setBusy] = useState(false);
  const upload = useRef();
  const operation = useRef(null);
  const selected = rows.find(row => row.id === activeId);
  const verified = rows.filter(row => row.evidence?.[mode]?.passed).length;
  const exportable = rows.some(row => row.evidence?.sandbox?.passed);

  async function run(work) {
    operation.current?.abort();
    const current = operation.current = new AbortController();
    setBusy(true);
    setMessage('');
    try {
      await work(current.signal);
    } catch (error) {
      if (!current.signal.aborted) setMessage(error.message || 'Something went wrong.');
    } finally {
      if (!current.signal.aborted) setBusy(false);
    }
  }

  function loadDemo(signal) {
    return api('demo', 'GET', {signal}).then(({endpoints}) => {
      if (signal.aborted) return;
      setImported(false);
      setRows(endpoints);
      setActiveId(endpoints.find(row => row.id === 'login')?.id);
      setFixture(null);
    });
  }

  useEffect(() => {
    run(loadDemo);
    return () => operation.current?.abort();
  }, []);

  function importFile(event) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    run(async signal => {
      if (file.size > 5 * 1024 * 1024) throw new Error('Choose a HAR file up to 5 MB.');
      let capture;
      try { capture = JSON.parse(await file.text()); } catch { throw new Error('This file does not contain valid HAR JSON.'); }
      if (signal.aborted) return;
      const discovered = inspectHar(capture);
      setImported(true);
      setRows(discovered);
      setActiveId(discovered[0]?.id ?? null);
      setFixture(null);
      setMessage(discovered.length ? 'Capture inspected on this device.' : 'The capture has no supported HTTP requests.');
    });
  }

  function verify(targets) {
    run(async signal => {
      setFixture(null);
      for (const row of targets) {
        const result = await api('verify/' + row.id + '/' + mode, 'POST', {signal});
        if (signal.aborted) return;
        setRows(previous => previous.map(item => item.id === row.id ? {...item, evidence: {...item.evidence, [mode]: result}} : item));
      }
      setMessage(mode === 'sandbox' ? 'Sandbox checks finished.' : 'Synthetic portal checks finished.');
    });
  }

  return <div className="shell">
    <aside className="rail">
      <a className="brand" href="/"><span className="logo"><Icon name="ghost" size={21}/></span> GhostAPI</a>
      <nav aria-label="Workspace">
        <div className="nav-caption">WORKSPACE</div>
        <a className="nav-active" href="#workspace"><Icon name="grid"/> Integration studio</a>
        <a href="#capture"><Icon name="upload"/> HAR import</a>
        <a href="#verification"><Icon name="shield"/> Verification</a>
        <div className="nav-caption tools-caption">TOOLS</div>
        <a href="/docs"><Icon name="code"/> API reference</a>
      </nav>
      <div className="rail-footer"><i/> Synthetic demo portal</div>
    </aside>
    <main id="workspace">
      <header className="topbar"><span>Workspace <b>/</b> {imported ? 'Imported capture' : 'Built-in demo'}</span><button className="button secondary" disabled={busy} onClick={() => run(loadDemo)}>Load demo</button></header>
      <div className="content">
        <div className="intro">
          <div><h1>Integration Studio</h1><p>Turn browser network traffic into reliable backend integrations.</p></div>
          <div className="switch" aria-label="Verification mode">{['sandbox', 'live'].map(value => <button key={value} aria-pressed={mode === value} disabled={busy} onClick={() => {setMode(value); setFixture(null);}}><Icon name={value === 'live' ? 'pulse' : 'box'} size={15}/>{value === 'live' ? 'Live demo' : 'Sandbox'}</button>)}</div>
        </div>
        <div className="metrics grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Metric title="Discovered endpoints" value={rows.length} icon="code" tone="violet"/>
          <Metric title="Verified endpoints" value={verified} icon="check" tone="green"/>
          <Metric title="Awaiting verification" value={rows.filter(row => !row.evidence?.[mode]).length} icon="clock" tone="amber"/>
        </div>
        <section id="capture" className="import panel">
          <div className="metric-icon violet"><Icon name="upload" size={20}/></div>
          <div><h2>Import network capture</h2><p className="muted">Chrome or Edge HAR · Up to 5 MB · Processed on this device</p></div>
          <input type="file" accept=".har,.json,application/json" ref={upload} hidden onChange={importFile}/>
          <button className="button primary" disabled={busy} onClick={() => upload.current.click()}>Choose HAR file <Icon name="arrow" size={15}/></button>
        </section>
        <div className="feedback" role="status">{message}</div>
        <div className="work-grid" id="verification">
          <section className="panel endpoint-list">
            <div className="section-head"><div><h2>Discovered endpoints</h2><p className="muted">{imported ? 'Redacted capture inventory' : 'Synthetic portal contracts'}</p></div>
              {!imported && <button className="button secondary" disabled={busy || !rows.length} onClick={() => verify(rows.filter(row => row.id !== 'submit'))}>Verify demo</button>}
            </div>
            <div className="table-label"><span>METHOD</span><span>ENDPOINT</span><span>STATUS</span></div>
            {!rows.length && <p className="empty muted">{busy ? 'Loading workspace…' : 'Import a HAR or load the built-in demo.'}</p>}
            {rows.map(row => <button key={row.id} className={'endpoint-row ' + (activeId === row.id ? 'selected' : '')} aria-pressed={activeId === row.id} onClick={() => {setActiveId(row.id); setFixture(null);}}>
              <span className={'method ' + row.method.toLowerCase()}>{row.method}</span>
              <span className="endpoint-path"><code>{row.path}</code>{row.origin && <small>{row.origin}{row.routeNumber ? ' · Route ' + row.routeNumber : ''} · {row.count} observed</small>}</span>
              <Health row={row} mode={mode} imported={imported}/>
            </button>)}
          </section>
          <section className="panel details">
            <div className="section-head"><div><h2>Endpoint inspector</h2><p className="muted">Request diagnostics and evidence</p></div><Icon name="shield"/></div>
            {selected ? <div className="detail-body" key={selected.id}>
              <div className="selected-path"><span className={'method ' + selected.method.toLowerCase()}>{selected.method}</span><code>{selected.path}</code></div>
              <h3>Security signals</h3>
              {selected.auth.length ? <ul>{selected.auth.map(item => <li key={item}><Icon name="shield" size={15}/>{item} detected</li>)}</ul> : <p className="muted">No authentication signals observed.</p>}
              {imported && <p className="muted">Values, origins, and unknown identifiers redacted.</p>}
              <h3>Response fields</h3><p className="mono muted">{selected.fields.join(', ') || 'No JSON fields observed'}</p>
              {imported ? <><h3>Capture evidence</h3><p className="muted">HTTP {selected.statusCodes.join(', ') || 'status unavailable'}{selected.query.length ? ' · Query keys: ' + selected.query.join(', ') : ''}</p><p className="muted">Imported routes remain pending. Verification runs against the built-in demo.</p></> : <><h3>Verification evidence</h3>
                {selected.evidence[mode] ? <p className="muted">HTTP {selected.evidence[mode].status} · {new Date(selected.evidence[mode].checkedAt).toLocaleString()}</p> : <p className="muted">{selected.id === 'submit' ? 'HTTP 501 · No executable contract.' : 'Run verification to record the result.'}</p>}
                <div className="detail-actions">
                  <button className="button secondary" disabled={busy || selected.id === 'submit'} onClick={() => verify([selected])}>Verify endpoint</button>
                  {mode === 'sandbox' && selected.evidence.sandbox?.passed && <button className="button secondary" disabled={busy} onClick={() => run(async signal => { const value = await api('fixtures/' + selected.id, 'GET', {signal}); if (!signal.aborted) setFixture({id: selected.id, body: value.body}); })}>View fixture</button>}
                </div>
                {fixture?.id === selected.id && <pre>{JSON.stringify(fixture.body, null, 2)}</pre>}
              </>}
            </div> : <p className="empty muted">Select an endpoint to inspect its evidence.</p>}
          </section>
        </div>
        <section className="panel import export"><div className="metric-icon violet"><Icon name="code"/></div><div><h2>Python adapter</h2><p className="muted">{exportable ? 'Export the verified demo contracts and offline fixtures.' : 'Run sandbox verification in the demo to unlock export.'}</p></div>
          {exportable ? <a className="button secondary" href="/api/studio/adapter">Download ZIP <Icon name="arrow" size={15}/></a> : <button className="button secondary" disabled>Download ZIP</button>}
        </section>
      </div>
    </main>
  </div>;
}

createRoot(document.getElementById('root')).render(<App/>);
