/* DODENA MATHEMARCH: native Home Assistant panel, no third-party resources. */
const NS = 'dodena_learning_manager';
const style = `
 :host{display:block;color:var(--primary-text-color);background:var(--primary-background-color);font-family:var(--paper-font-body1_-_font-family,Roboto,Arial,sans-serif);min-height:100vh;--accent:var(--primary-color,#d81b25)}
 
 *{box-sizing:border-box}
 
 .shell{max-width:1180px;margin:auto;padding:16px 24px 40px}
 .header{display:flex;align-items:center;gap:12px;padding:8px 0 18px;flex-wrap:wrap}
 .brand{border-left:5px solid #d5202b;padding-left:13px;flex:1}
 .brand h1{font-size:clamp(22px,3vw,30px);margin:0;letter-spacing:-.03em}
 .muted{color:var(--secondary-text-color);font-size:13px}
 .nav{display:flex;gap:6px;overflow:auto;padding-bottom:8px;border-bottom:1px solid var(--divider-color)}
 button,select,input,textarea{font:inherit;color:inherit;border:1px solid var(--divider-color,#aaa);background:var(--card-background-color);border-radius:8px;padding:10px 12px}
 button{cursor:pointer;white-space:nowrap}
 button:hover,button:focus-visible{border-color:var(--accent)}
 button.active,.primary{background:var(--accent);color:var(--text-primary-color,#fff);border-color:var(--accent)}
 button:disabled{opacity:.5;cursor:default}
 select{max-width:100%}
 .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:14px;margin:14px 0}
 .card{background:var(--ha-card-background,var(--card-background-color));border:1px solid var(--divider-color,#ddd);border-radius:14px;padding:16px;min-width:0}
 .card h2{font-size:17px;margin:0 0 12px}
 .metric{font-size:29px;font-weight:650;margin:5px 0}
 .row{display:flex;gap:12px;align-items:center;flex-wrap:wrap;justify-content:space-between;border-top:1px solid var(--divider-color);padding:11px 0}
 .row:first-of-type{border-top:0}
 .row>div{min-width:0;overflow-wrap:anywhere}
 .row button{flex-shrink:0}
 .list{margin:0;padding:0;list-style:none}
 .pill{font-size:12px;display:inline-block;border:1px solid var(--divider-color);border-radius:20px;padding:4px 8px;white-space:nowrap}
 .bar{height:9px;border-radius:20px;background:var(--divider-color,#ddd);overflow:hidden;margin:6px 0 12px}
 .fill{height:100%;background:var(--accent)}
 .controls{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
 .controls label{display:flex;flex-direction:column;gap:5px;font-size:12px;color:var(--secondary-text-color)}
 .controls input,.controls select,.controls textarea{font-size:14px;color:var(--primary-text-color);max-width:100%}
 .wide{width:100%}
 .chart{display:flex;align-items:end;gap:3px;height:120px;padding:10px 0}
 .history-chart{display:flex;align-items:end;gap:6px;overflow:auto;height:150px;padding:8px 0}
 .history-group{display:flex;gap:3px;align-items:end;height:100%;flex:1;min-width:16px}
 .history-group span{flex:1;background:var(--accent);border-radius:3px 3px 0 0}
 .history-group .targetbar{background:var(--secondary-text-color)}
 .chart div{flex:1;border-radius:3px 3px 0 0;background:var(--accent);min-width:2px}
 .alert{padding:12px;border:1px solid var(--error-color,#b00020);border-radius:10px;color:var(--error-color,#b00020);margin:10px 0}
 .progressrow{display:grid;grid-template-columns:92px 1fr 44px;gap:8px;align-items:center;font-size:13px;margin:7px 0}
 .progressrow .bar{margin:0}
 .progressrow.target .fill{background:var(--secondary-text-color)}
 a{color:var(--primary-color);overflow-wrap:anywhere}
 .menu{display:none}
 .top{margin:16px 0 0;font-size:20px}
 form{margin-top:12px}
 .full{grid-column:1/-1}
 .small{font-size:13px}
 .tablewrap{overflow:auto}
 table{width:100%;border-collapse:collapse;text-align:left}
 td,th{padding:10px 8px;border-bottom:1px solid var(--divider-color);white-space:nowrap}
 th{font-size:12px;color:var(--secondary-text-color);font-weight:500}
 .nowrap{white-space:nowrap}
 .space{margin-top:12px}
 
 @media(max-width:600px){
 .shell{padding:12px}
 .header{gap:8px}
 .menu{display:inline-flex}
 .nav{gap:4px}
 .nav button{padding:9px 10px}
 .row{align-items:flex-start}
 .card{padding:13px}
 .controls label{width:100%}
 .controls select,.controls input{width:100%}
 }
 
`;
const WEEKDAYS = {
  monday:'Montag',tuesday:'Dienstag',wednesday:'Mittwoch',thursday:'Donnerstag',friday:'Freitag',saturday:'Samstag',sunday:'Sonntag'
};
const METHODS = {
  retrieval:'Abrufübung',application:'Anwendungsaufgaben',review:'Wiederholung',orientation:'Orientierung',guided_study:'Angeleitetes Lernen',self_explanation:'Selbsterklärung',reading:'Lesen',mixed_practice:'Gemischte Übungen',error_correction:'Fehlerkorrektur'
};
function el(tag, cls, value){
  const n=document.createElement(tag);
  if(cls)n.className=cls;
  if(value!==undefined&&value!==null)n.textContent=String(value);
  return n;
}
function add(target,...nodes){
  for(const node of nodes)if(node)target.append(node);
  return target;
}
function metric(label,value,suffix=''){
  return add(el('div','card'),el('div','muted',label),el('div','metric',value==null?'—':`${value}${suffix}`));
}
function card(title){
  return add(el('section','card'),el('h2','',title));
}
function button(label,fn,cls=''){
  const b=el('button',cls,label);
  b.type='button';
  b.addEventListener('click',fn);
  return b;
}
function option(value,label){
  const o=el('option','',label);
  o.value=value;
  return o;
}
function select(entries,value,fn){
  const s=el('select');
  for(const [v,label] of entries)s.append(option(v,label));
  s.value=value??'';
  if(fn)s.addEventListener('change',()=>fn(s.value));
  return s;
}
function input(type,value,placeholder=''){
  const i=el('input');
  i.type=type;
  i.value=value??'';
  i.placeholder=placeholder;
  return i;
}
function label(text,node){
  return add(el('label','',text),node);
}
function empty(text){
  return el('p','muted',text);
}
function line(title,detail){
  return add(el('div','row'),add(el('div'),el('div','',title),detail?el('div','muted',detail):null));
}
function bar(value){
  const wrap=el('div','bar');
  const fill=el('div','fill');
  fill.style.width=`${Math.max(0,Math.min(100,Number(value)||0))}%`;
  wrap.append(fill);
  return wrap;
}
function percent(value){
  return value==null?'—':`${value} %`;
}
function minute(value){
  return value==null?'—':`${Number(value).toLocaleString('de-DE',{maximumFractionDigits:2})} min`;
}
function progressRow(label,value,target=false){
  return add(el('div',`progressrow${target?' target':''}`),el('span','',label),bar(value),el('span','',percent(value)));
}
class MathemarchPanel extends HTMLElement {
  constructor(){
    super();
    this.attachShadow({
      mode:'open'
    });
    this.tab='Übersicht';
    this.offset=0;
    this.exam='';
    this.subject='';
    this.generation=0;
    this.busy=false;
  }
  set hass(value){
    const previous=this._hass?.user?.id;
    this._hass=value;
    if(previous&&previous!==value?.user?.id){
      this.generation++;
      this.data=null;
      this.pendingLog=null;
      this.child='';
      this.exam='';
      this.subject='';
      this.offset=0;
      this.busy=false;
      this.error='';
    }
    if(this.isConnected&&!this.data&&!this.busy&&!this.error)this.load();
  }
  set narrow(value){
    this._narrow=value;
  }
  connectedCallback(){
    this.render();
    if(this._hass&&!this.data&&!this.busy)this.load();
  }
  disconnectedCallback(){
    this.generation++;
    this.busy=false;
    this.data=null;
  }
  async load(){
    if(!this._hass||this.busy)return;
    this.busy=true;
    this.error='';
    const generation=++this.generation;
    this.render();
    try{
      const data=await this._hass.callWS({
        type:`${NS}/panel`,...(this.child?{
          child_id:this.child
        }:{
        }),...(this.exam?{
          exam_id:this.exam
        }:{
        }),...(this.subject?{
          subject:this.subject
        }:{
        }),offset:this.offset
      });
      if(generation!==this.generation||!this.isConnected)return;
      this.data=data;
      this.child=data.child_id;
    }catch(e){
      if(generation!==this.generation)return;
      this.data=null;
      this.error='MATHEMARCH ist nicht verfügbar oder du hast keinen Zugriff auf dieses Lernprofil.';
    }finally{
      if(generation===this.generation){
        this.busy=false;
        this.render();
      }
    }
  }
  async action(action,data){
    if(this.busy||!this.data)return;
    this.busy=true;
    this.error='';
    this.render();
    const generation=++this.generation;
    try{
      await this._hass.callWS({
        type:`${NS}/panel_action`,child_id:this.child,action,data
      });
      if(generation!==this.generation||!this.isConnected)return;
      if(action==='log_study')this.pendingLog=null;
      this.busy=false;
      await this.load();
    }catch(e){
      if(generation===this.generation){
        this.error='Änderung nicht gespeichert. Bitte Eingaben und Berechtigung prüfen.';
        this.busy=false;
        this.render();
      }
    }
  }
  render(){
    const root=this.shadowRoot;
    root.replaceChildren();
    root.append(el('style','',style));
    const shell=el('main','shell');
    root.append(shell);
    const menu=button('☰',()=>this.dispatchEvent(new CustomEvent('hass-toggle-menu',{
      bubbles:true,composed:true
    })), 'menu');
    menu.setAttribute('aria-label','Seitenleiste öffnen');
    const brand=add(el('div','brand'),el('h1','','DODENA MATHEMARCH'),el('div','muted',this.data?this.data.date:'Lernübersicht'));
    const reload=button('Aktualisieren',()=>this.load());
    reload.disabled=this.busy;
    add(shell,add(el('header','header'),menu,brand,reload));
    if(this.error)shell.append(el('div','alert',this.error));
    if(!this.data){
      shell.append(empty(this.busy?'Daten werden geladen …':'Keine Lerndaten verfügbar.'));
      return;
    }
    const data=this.data;
    const names=data.children.map(c=>[c.id,c.name]);
    const childSelection=select(names,this.child,v=>{
      this.child=v;
      this.exam='';
      this.subject='';
      this.offset=0;
      this.data=null;
      this.load();
    });
    childSelection.disabled=this.busy;
    const tabs=['Übersicht','Lernplanung','Lernjournal','Prüfungen','Bildschirmzeit',...(data.admin?['Einstellungen']:[])];
    if(!tabs.includes(this.tab))this.tab='Übersicht';
    const nav=el('nav','nav');
    nav.setAttribute('aria-label','MATHEMARCH Bereiche');
    for(const tab of tabs)nav.append(button(tab,()=>{
      this.tab=tab;
      this.render();
    },this.tab===tab?'active':''));
    add(shell,add(el('div','controls'),label('Lernprofil',childSelection),this.busy?empty('Aktualisiere …'):null),nav);
    const content=el('div');
    shell.append(content);
    switch(this.tab){
      case 'Übersicht':this.overview(content,data);
      break;
      case 'Lernplanung':this.planning(content,data);
      break;
      case 'Lernjournal':this.journal(content,data);
      break;
      case 'Prüfungen':this.exams(content,data);
      break;
      case 'Bildschirmzeit':this.screen(content,data);
      break;
      case 'Einstellungen':this.settings(content,data);
      break;
    }
  }
  overview(root,d){
    const t=d.journal.totals;
    add(root,el('h2','top',`Heute · ${d.name}`),add(el('div','grid'),metric('Lernbudget',d.plan.budget_minutes,' min'),metric('Erfasst',t.today,' min'),metric('Offene Lernaufgaben',d.plan.confirmed_open_today),metric('Prüfungen',d.plan.upcoming_exams)));
    if(d.children.length>1){
      const group=card('Familie heute');
      for(const c of d.children)group.append(line(c.name,minute(c.today)));
      root.append(group);
    }
    const chart=card('Lernaktivität · 28 Tage');
    const data=d.journal.daily||[];
    const max=Math.max(1,...data.map(r=>Number(r.minutes)||0));
    const bars=el('div','chart');
    for(const r of data){
      const b=el('div');
      b.style.height=`${100*(Number(r.minutes)||0)/max}%`;
      b.title=`${r.date}: ${minute(r.minutes)}`;
      bars.append(b);
    }
    add(chart,bars,el('div','muted',`${data[0]?.date||''} bis ${data.at(-1)?.date||''}`));
    root.append(chart);
  }
  planning(root,d){
    const grid=el('div','grid');
    root.append(grid);
    const school=card('Hausaufgaben');
    for(const a of d.plan.homework_items||[])school.append(line(a.title,`${a.due||'Ohne Frist'} · ${minute(a.minutes)} geschätzt`));
    if(!d.plan.homework_items?.length)school.append(empty('Keine berücksichtigten Hausaufgaben im heutigen Plan.'));
    const tasks=card('Prüfungsvorbereitung');
    for(const a of d.tasks||[])tasks.append(line(a.title,`${a.due} · ${minute(a.minutes)}`));
    if(!d.tasks?.length)tasks.append(empty('Keine bestätigten offenen Lernaufgaben.'));
    const p6=card('phase6');
    if(!d.phase6_connected)p6.append(empty('Nicht verbunden.'));
    else if(d.phase6.status!=='available')p6.append(empty('Aktuelle Daten nicht verfügbar.'));
    else{
      for(const r of d.phase6.recommendations||[]){
        const assigned=(d.phase6.plan||[]).find(p=>p.collection===r.collection);
        p6.append(line(r.title,`${r.remaining_cards} fällig · ${assigned?.cards||0} im Lernplan`));
      }
      if(!d.phase6.recommendations?.length)p6.append(empty('Keine bestätigten Tagesempfehlungen.'));
    }
    add(grid,school,tasks,p6);
  }
  journal(root,d){
    const j=d.journal;
    add(root,add(el('div','grid'),metric('Heute',j.totals.today,' min'),metric('Diese Woche',j.totals.week,' min'),metric('Diesen Monat',j.totals.month,' min')));
    const filters=el('div','controls');
    const subjects=j.subjects||[];
    if(this.subject&&!subjects.includes(this.subject))this.subject='';
    add(filters,label('Fach',select([['','Alle'],...subjects.map(v=>[v,v])],this.subject,v=>{
      this.subject=v;
      this.offset=0;
      this.load();
    })),label('Prüfung',select([['','Alle'],...(j.exam_index||[]).map(r=>[r.id,`${r.subject} · ${r.date}`])],this.exam,v=>{
      this.exam=v;
      this.offset=0;
      this.load();
    })));
    root.append(filters);
    const list=card('Lernaktivitäten');
    for(const r of j.activities||[]){
      if(this.subject&&r.subject!==this.subject)continue;
      const row=line(`${r.subject||'Lernen'} · ${r.title||METHODS[r.method]||''}`,`${r.completed_on} · ${minute(r.minutes)} · ${r.source==='phase6'?'phase6':r.source==='manual'?'Manuell':'Lernaufgabe'}${r.status==='reopened'?' · zurückgenommen':''}`);
      if(d.admin&&r.source==='manual'){
        add(row,button('Löschen',()=>{
          if(confirm('Manuellen Eintrag löschen?'))this.action('delete_study',{
            activity_id:r.activity_id
          });
        }));
      }
      if(d.admin&&r.source==='phase6'&&r.status==='completed'&&r.mapped_subject){
        const controls=el('div','controls');
        const idx=j.exam_index||[];
        const ex=select([['','Nicht zuordnen'],...idx.map(x=>[x.id,`${x.subject} · ${x.date}`])],'');
        const topic=input('text','','Thema (falls vorgegeben)');
        const save=button('Zuordnen',()=>this.action('link_phase6',{
          activity_id:r.activity_id,exam_id:ex.value,topic:topic.value
        }));
        add(controls,ex,topic,save);
        row.append(controls);
      }
      list.append(row);
    }
    if(!j.activities?.length)list.append(empty('Keine Lernaktivitäten im gewählten Zeitraum.'));
    const pages=el('div','controls');
    const back=button('Zurück',()=>{
      this.offset=Math.max(0,this.offset-50);
      this.load();
    });
    back.disabled=this.offset===0;
    const next=button('Weiter',()=>{
      this.offset+=50;
      this.load();
    });
    next.disabled=this.offset+50>=j.activity_count;
    add(pages,back,el('span','muted',`${Math.min(this.offset+1,j.activity_count)}–${Math.min(this.offset+50,j.activity_count)} / ${j.activity_count}`),next);
    add(list,pages);
    root.append(list);
    const log=card('Eigene Lernaktivität erfassen');
    const form=el('form','controls');
    const subject=input('text','','z. B. Englisch');
    subject.required=true;
    subject.maxLength=80;
    const day=input('date',d.date);
    day.max=d.date;
    day.required=true;
    const mins=input('number',10);
    mins.min=1;
    mins.max=360;
    mins.required=true;
    const method=select(Object.entries(METHODS),'retrieval');
    const exam=select([['','Keine Prüfung'],...(j.exam_index||[]).map(x=>[x.id,`${x.subject} · ${x.date}`])],'');
    const topic=input('text','','Optional');
    topic.maxLength=160;
    const submit=el('button','primary','Eintragen');
    submit.type='submit';
    submit.disabled=this.busy;
    form.addEventListener('submit',e=>{
      e.preventDefault();
      const payload={
        subject:subject.value,date:day.value,minutes:Number(mins.value),method:method.value,exam_id:exam.value,topic:topic.value
      };
      const key=JSON.stringify([this.child,payload]);
      if(this.pendingLog?.key!==key)this.pendingLog={
        key,id:'manual_'+crypto.getRandomValues(new Uint32Array(4)).join('_')
      };
      this.action('log_study',{
        ...payload,activity_id:this.pendingLog.id
      });
    });
    add(form,label('Fach',subject),label('Datum',day),label('Minuten',mins),label('Methode',method),label('Prüfung',exam),label('Thema',topic),submit);
    add(log,empty('phase6-Lernzeit wird automatisch übernommen – bitte nicht erneut manuell eintragen.'),form);
    root.append(log);
  }
  exams(root,d){
    const idx=d.journal.exam_index||[];
    const chosen=select([['','Alle Prüfungen'],...idx.map(r=>[r.id,`${r.subject} · ${r.date}`])],this.exam,v=>{
      this.exam=v;
      this.offset=0;
      this.load();
    });
    root.append(add(el('div','controls'),label('Prüfung',chosen)));
    for(const e of d.journal.exams||[]){
      const c=card(`${e.subject} · ${e.exam_date}`);
      const p=e.latest_progress||{
      };
      add(c,progressRow('Ist',p.progress),progressRow('Soll',p.target,true),el('div','muted',e.archived?'Archiviert':`${p.closed_goals??'—'} Ziele abgeschlossen`));
      for(const g of p.goals||[])c.append(line(g.goal,g.closed?'Abgeschlossen':g.state||'Offen'));
      const h=Object.entries(e.history||{
      }).sort((a,b)=>a[0].localeCompare(b[0]));
      if(h.length){
        const chart=el('div','history-chart');
        chart.setAttribute('aria-label','Soll und Ist nach Datum');
        for(const [date,row] of h){
          const pair=el('div','history-group');
          for(const [field,cls] of [['target','targetbar'],['progress','']]){
            const b=el('span',cls);
            b.style.height=`${Math.max(0,Math.min(100,Number(row[field])||0))}%`;
            b.title=`${date} · ${field==='target'?'Soll':'Ist'}: ${percent(row[field])}`;
            pair.append(b);
          }
          chart.append(pair);
        }
        add(c,chart,el('div','muted','Grau: Soll · Farbe: Ist'));
        const table=el('table');
        const head=el('tr');
        for(const title of ['Datum','Soll','Ist'])head.append(el('th','',title));
        table.append(head);
        for(const [day,row] of h){
          const tr=el('tr');
          for(const val of [day,percent(row.target),percent(row.progress)])tr.append(el('td','',val));
          table.append(tr);
        }
        c.append(add(el('div','tablewrap'),table));
      }
      if(d.admin&&!e.archived){
        const box=el('textarea');
        box.value=(e.topics||[]).join('\n');
        box.rows=4;
        box.className='wide';
        add(c,el('p','muted','Prüfungsthemen (je Zeile ein Thema)'),box,button('Themen speichern',()=>this.action('set_journal_topics',{
          exam_id:e.exam_id,topics:box.value
        })));
      }
      root.append(c);
    }
    if(!d.journal.exams?.length)root.append(empty('Keine Prüfung im Lernjournal vorhanden.'));
  }
  screen(root,d){
    const s=d.screen_time;
    const c=card('Freie Bildschirmzeit · Vorwoche');
    add(c,el('div','metric',percent(s.weekly?.percent)),empty(s.enabled?'Automatische Übertragung an Family Link aktiv.':'Automatische Übertragung deaktiviert.'));
    if(s.weekly)add(c,el('div','muted',`${s.weekly.week_start} – ${s.weekly.week_end}`),bar(s.weekly.percent));
    else c.append(empty('Kein vollständiger Wochenfortschritt verfügbar. Limits werden nicht verändert.'));
    if(s.days){
      const table=el('table');
      const h=el('tr');
      for(const a of ['Tag','Grundzeit','Neue Zeit','Status'])h.append(el('th','',a));
      table.append(h);
      for(const r of s.days){
        const tr=el('tr');
        for(const v of [WEEKDAYS[r.day],minute(r.base),minute(r.minutes),s.receipt?.days?.[r.day]?.status==='confirmed'?'Bestätigt':s.receipt?.days?.[r.day]?.status||'—'])tr.append(el('td','',v));
        table.append(tr);
      }
      c.append(add(el('div','tablewrap'),table));
    }
    root.append(c);
  }
  settings(root,d){
    const c=card('Integration konfigurieren');
    add(c,line('phase6',d.phase6_connected?'Verbunden':'Nicht verbunden'),line('Family Link',d.screen_time.enabled?'Aktiv':'Deaktiviert'),empty('Kinder, Datenquellen, Benachrichtigungen, phase6, Bildschirmzeit und Zugriffsrechte werden in den Integrationsoptionen eingestellt.'));
    const link=el('a','','Zu Geräte & Dienste');
    link.href='/config/integrations';
    add(c,link);
    root.append(c);
  }
}
if(!customElements.get('dodena-mathemarch-panel'))customElements.define('dodena-mathemarch-panel',MathemarchPanel);
