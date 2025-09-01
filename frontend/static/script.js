// Set this to your backend URL if different
const API_BASE = "http://127.0.0.1:5000";

const form = document.getElementById('entry-form');
const titleEl = document.getElementById('title');
const contentEl = document.getElementById('content');
const statusEl = document.getElementById('form-status');
const entriesEl = document.getElementById('entries');

let chart;
async function fetchEntries(){
  const res = await fetch(`${API_BASE}/api/entries`);
  if(!res.ok){ throw new Error('Failed to fetch entries'); }
  return res.json();
}

function renderEntries(list){
  entriesEl.innerHTML = '';
  list.forEach(e=>{
    const div = document.createElement('div');
    div.className = 'entry';
    const emotions = e.emotions || {};
    const chips = Object.entries(emotions).slice(0,5).map(([k,v])=>`<span class="badge">${k}: ${(v*100).toFixed(0)}%</span>`).join(' ');
    div.innerHTML = `
      <div class="meta">#${e.id} • ${new Date(e.created_at).toLocaleString()} • <strong>${e.sentiment_label||'n/a'}</strong></div>
      <h3>${e.title}</h3>
      <p>${e.content}</p>
      <div>${chips}</div>
      <div class="actions">
        <button onclick="editEntry(${e.id})">Edit</button>
        <button class="secondary" onclick="deleteEntry(${e.id})">Delete</button>
      </div>
    `;
    entriesEl.appendChild(div);
  });
}

async function drawChart(list){
  const ctx = document.getElementById('moodChart').getContext('2d');

  // aggregate by date (YYYY-MM-DD)
  const byDate = {};
  list.forEach(e=>{
    const d = new Date(e.created_at);
    const key = d.toISOString().slice(0,10);
    if(!byDate[key]) byDate[key] = [];
    byDate[key].push(e.emotions||{});
  });
  const labels = Object.keys(byDate).sort();
  const series = {joy:[], sadness:[], fear:[], anger:[], neutral:[]};
  labels.forEach(day=>{
    const arr = byDate[day];
    const avg = (k)=> arr.map(o=>o[k]||0).reduce((a,b)=>a+b,0) / arr.length;
    series.joy.push(avg('joy'));
    series.sadness.push(avg('sadness'));
    series.fear.push(avg('fear'));
    series.anger.push(avg('anger'));
    series.neutral.push(avg('neutral'));
  });

  const data = {
    labels,
    datasets: [
      {label:'Joy (Happy)', data: series.joy, tension:0.3},
      {label:'Sadness', data: series.sadness, tension:0.3},
      {label:'Fear (Anxious)', data: series.fear, tension:0.3},
      {label:'Anger', data: series.anger, tension:0.3},
      {label:'Neutral', data: series.neutral, tension:0.3},
    ]
  };
  if(chart){ chart.destroy(); }
  chart = new Chart(ctx, {
    type:'line',
    data,
    options:{
      responsive:true,
      scales:{ y:{ beginAtZero:true, max:1 } },
      plugins:{ legend:{ position:'bottom' } }
    }
  });
}

form.addEventListener('submit', async (e)=>{
  e.preventDefault();
  statusEl.textContent = 'Saving...';
  const payload = { title: titleEl.value.trim(), content: contentEl.value.trim() };
  if(!payload.title || !payload.content){
    statusEl.textContent = 'Please fill in both fields.';
    return;
  }
  const res = await fetch(`${API_BASE}/api/entries`, {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify(payload)
  });
  if(res.ok){
    statusEl.textContent = 'Saved!';
    titleEl.value = '';
    contentEl.value = '';
    const list = await fetchEntries();
    renderEntries(list);
    drawChart(list);
  } else {
    const t = await res.text();
    statusEl.textContent = 'Error: ' + t;
  }
});

document.getElementById('reset-btn').addEventListener('click', ()=>{
  titleEl.value = ''; contentEl.value=''; statusEl.textContent='';
});

async function editEntry(id){
  const title = prompt('New title?');
  if(title===null) return;
  const content = prompt('New content?');
  if(content===null) return;
  const res = await fetch(`${API_BASE}/api/entries/${id}`, {
    method:'PUT',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({title, content})
  });
  const list = await fetchEntries();
  renderEntries(list);
  drawChart(list);
}

async function deleteEntry(id){
  if(!confirm('Delete this entry?')) return;
  await fetch(`${API_BASE}/api/entries/${id}`, { method:'DELETE' });
  const list = await fetchEntries();
  renderEntries(list);
  drawChart(list);
}

// initial load
(async()=>{
  try{
    const list = await fetchEntries();
    renderEntries(list);
    drawChart(list);
  }catch(e){
    statusEl.textContent = 'Backend not reachable. Start Flask first.';
  }
})();
