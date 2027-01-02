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
 .card+.card{margin-top:12px}
 .grid>.card+.card{margin-top:0}
 .card h2{font-size:17px;margin:0 0 12px}
 .metric{font-size:29px;font-weight:650;margin:5px 0;overflow-wrap:anywhere}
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
const SETTINGS_ACTIONS=new Set(['save_settings','save_screen','save_notifications','save_signal','save_signal_parents','assign_grading_school','save_grading_policy']);
const canManage=d=>Boolean(d.can_manage??d.admin);
const SCALE_OPTIONS=[['grade','Schulnote (1–6, +/− oder Komma)'],['points','Punkte (0–100)']];
const GRADE_KINDS=[['exam','Klassenarbeit'],['test','Test'],['oral','Mündlich'],['presentation','Referat'],['practical','Praktisch'],['other','Sonstiges']];
function gradeText(row){
  const a=row.assessment;
  const normalized=Number(row.grade).toLocaleString('de-DE',{maximumFractionDigits:4});
  return a?(a.scale==='points'?a.original+' Punkte · Note '+normalized:a.original+' · Rechenwert '+normalized):normalized;
}
const PARTS={learning:'Prüfungsvorbereitung',homework:'Hausaufgaben',phase6:'phase6',grades:'Notenrückmeldung'};
const STATUS={open:'Offen',completed:'Erledigt',late:'Verspätet / offen',unknown:'Unklar',excused:'Entschuldigt',waiting:'Noch nicht zurückgegeben',returned:'Rückmeldung fällig',reported:'Gemeldet – Bestätigung offen',confirmed:'Bestätigt',excluded:'Nicht relevant'};
const REVIEW=[['confirmed','Erledigt'],['partial','Teilweise erledigt'],['not_done','Nicht erledigt'],['excused','Entschuldigt'],['unclear','Unklar']];
function toggle(value){
  const node=input('checkbox');
  node.checked=Boolean(value);
  return node;
}
function settingNumber(node){
  // Clearing an input is not the same as intentionally selecting zero.
  return String(node.value).trim()===''?null:Number(node.value);
}
function numericInput(value,min,max,step=1){
  const node=input('number',value);
  node.min=min;node.max=max;node.step=step;
  return node;
}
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
function metric(label,value){
  return add(el('div','card'),el('div','muted',label),el('div','metric',value??'—'));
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
// Only the display is rounded; all calculations use the exact time.
function minute(value){
  if(value==null)return '—';
  const minutes=Number(value);
  return minutes>0&&minutes<1?'< 1 min':`${Math.round(minutes).toLocaleString('de-DE')} min`;
}
function longDate(iso){
  const [year,month,day]=iso.split('-').map(Number);
  return new Date(year,month-1,day).toLocaleDateString('de-DE',{day:'numeric',month:'long',year:'numeric'});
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
    this.checkOffset=0;
    this.gradeOffset=0;
    this.schoolYear='';
    this.gradeEdit=null;
    this.exam='';
    this.subject='';
    this.generation=0;
    this.busy=false;
    this.clearSettingsState();
  }
  set hass(value){
    const previous=this._hass?.user?.id;
    this._hass=value;
    if(previous&&previous!==value?.user?.id){
      this.generation++;
      this.data=null;
      this.pendingLog=null;
      this.clearSettingsState();
      this.notice='';
      this.child='';
      this.exam='';
      this.subject='';
      this.offset=0;
      this.checkOffset=0;this.gradeOffset=0;this.schoolYear='';this.gradeEdit=null;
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
    if(this.timerTicker)clearInterval(this.timerTicker);
    this.timerTicker=null;
    this.generation++;
    this.busy=false;
    this.data=null;
    this.clearSettingsState();
  }
  clearSettingsState(){
    // Drafts may contain private notification settings. Keep them only in
    // this panel instance and never carry them across users or profiles.
    this.settingsDrafts={};
    this.settingsReaders={};
    this.settingsFeedbackNodes={};
    this.settingsStatus={};
    this.committedSettings=new Set();
  }
  trackSettings(action,fields){
    const read=()=>Object.fromEntries(Object.entries(fields).map(([k,node])=>[
      k,node.type==='checkbox'?Boolean(node.checked):node.value
    ]));
    const draft=this.settingsDrafts[action];
    if(draft){
      for(const [k,node] of Object.entries(fields)){
        if(!Object.prototype.hasOwnProperty.call(draft,k))continue;
        if(node.type==='checkbox')node.checked=draft[k];
        else node.value=draft[k];
      }
    }
    const remember=()=>{this.settingsDrafts[action]=read();};
    const changed=()=>{
      remember();
      this.settingsStatus[action]={text:'Ungespeicherte Änderungen.'};
      const status=this.settingsFeedbackNodes[action];
      if(status){
        status.textContent=this.settingsStatus[action].text;
        status.className='muted';
        status.setAttribute('role','status');
        status.hidden=false;
      }
    };
    for(const node of Object.values(fields)){
      node.disabled=this.busy||this.committedSettings.size>0;
      node.addEventListener('input',changed);
      node.addEventListener('change',changed);
    }
    this.settingsReaders[action]=remember;
  }
  settingsFeedback(action){
    const status=this.settingsStatus[action];
    const node=el('p',status?.error?'alert':'muted',status?.text||'');
    node.setAttribute('role',status?.error?'alert':'status');
    node.hidden=!status;
    this.settingsFeedbackNodes[action]=node;
    return node;
  }
  settingsButton(label,action,payload){
    const control=button(label,()=>this.action(action,payload()),'primary');
    control.disabled=this.busy||this.committedSettings.size>0;
    return control;
  }
  async readPanel(request,generation,retry){
    // A settings update reloads the HA config entry. Retry reads only;
    // never retry a write that might already have been accepted.
    const delays=[500,1000,1500,2000,3000,3000];
    for(let i=0;;i++){
      try{return await this._hass.callWS(request);}
      catch(e){
        if(!retry||e?.code!=='not_found'||i>=delays.length||
           generation!==this.generation||!this.isConnected)throw e;
        await new Promise(resolve=>setTimeout(resolve,delays[i]));
        if(generation!==this.generation||!this.isConnected)throw e;
      }
    }
  }
  async load(){
    if(!this._hass||this.busy)return;
    this.busy=true;
    this.error='';
    const generation=++this.generation;
    this.render();
    try{
      const data=await this.readPanel({
        type:`${NS}/panel`,...(this.child?{
          child_id:this.child
        }:{
        }),...(this.exam?{
          exam_id:this.exam
        }:{
        }),...(this.subject?{
          subject:this.subject
        }:{
        }),offset:this.offset,check_offset:this.checkOffset,grade_offset:this.gradeOffset,
        ...(this.schoolYear?{school_year:this.schoolYear}:{})
      },generation,this.committedSettings.size>0);
      if(generation!==this.generation||!this.isConnected)return;
      if(!canManage(data)||(this.child&&data.child_id!==this.child))this.clearSettingsState();
      if(this.data?.settings?.grading_school!==data.settings?.grading_school){
        delete this.settingsDrafts.save_grading_policy;
        delete this.settingsStatus.save_grading_policy;
      }
      this.data=data;
      this.child=data.child_id;
      for(const action of this.committedSettings){
        delete this.settingsDrafts[action];
        this.settingsStatus[action]={text:'Erfolgreich gespeichert.'};
      }
      this.committedSettings.clear();
    }catch(e){
      if(generation!==this.generation)return;
      if(this.committedSettings.size&&e?.code!=='unauthorized'){
        this.error='Speicherung bestätigt. Gespeicherte Werte konnten noch nicht geladen werden – bitte aktualisieren.';
        for(const action of this.committedSettings)
          this.settingsStatus[action]={error:true,text:'Gespeichert, aber Anzeige noch nicht aktualisiert.'};
      }else{
        this.data=null;
        if(e?.code==='unauthorized')this.clearSettingsState();
        this.error='MATHEMARCH ist nicht verfügbar oder du hast keinen Zugriff auf dieses Lernprofil.';
      }
    }finally{
      if(generation===this.generation){
        this.busy=false;
        this.render();
      }
    }
  }
  async action(action,data){
    if(this.busy||!this.data)return;
    const saving=SETTINGS_ACTIONS.has(action);
    if(saving&&this.committedSettings.size)return; // Refresh acknowledged changes first.
    if(saving){
      this.settingsReaders[action]?.();
      this.settingsStatus[action]={text:'Wird gespeichert …'};
    }
    this.busy=true;
    this.error='';
    this.notice='';
    this.render();
    const generation=++this.generation;
    try{
      const result=await this._hass.callWS({
        type:`${NS}/panel_action`,child_id:this.child,action,data
      });
      if(generation!==this.generation||!this.isConnected)return;
      if(action==='log_study')this.pendingLog=null;
      if(['add_grade','update_grade','delete_grade'].includes(action))this.gradeEdit=null;
      if(action==='recalculate_week'){
        const detail=(result.blockers||[]).join(' ');
        this.notice=result.status==='applied'
          ?'Neu berechnet: 7 von 7 Tageslimits bestätigt.'
          :result.status==='partial'
            ?`Neuberechnung: ${result.confirmed} von 7 Tageslimits bestätigt. Bitte Status prüfen.`
            :`Tagesauswahl gespeichert. Keine neue Übertragung. ${detail}`;
      }
      if(action==='test_signal')this.notice=`Signal-Test: ${result.accepted} durch den Dienst angenommen.`;
      if(saving){
        this.committedSettings.add(action);
        this.settingsStatus[action]={text:'Gespeichert – Werte werden neu geladen …'};
      }
      this.busy=false;
      await this.load();
    }catch(e){
      if(generation===this.generation){
        if(saving){
          let message='Speicherung nicht bestätigt. Bitte aktualisieren, bevor du erneut speicherst.';
          if(e?.code==='invalid_format'||e?.code==='unauthorized'){
            message=action==='save_screen'&&e?.code==='invalid_format'
              ?'Nicht gespeichert. Bitte Entitäten, Minutenwerte und Bestätigung prüfen.'
              :'Nicht gespeichert. Bitte Eingaben und Berechtigung prüfen.';
          }
          this.settingsStatus[action]={error:true,text:message};
          this.error=message;
          if(e?.code==='unauthorized'){
            this.clearSettingsState();
            this.data=null;
          }
        }else this.error=action==='recalculate_week'?'Neuberechnung nicht bestätigt. Bitte aktualisieren und den Übertragungsstatus prüfen.':action==='test_signal'?'Signal-Test nicht bestätigt. Bitte gespeicherte Empfänger und Dienst prüfen.':'Änderung nicht gespeichert. Bitte Eingaben und Berechtigung prüfen.';
        this.busy=false;
        this.render();
      }
    }
  }
  render(){
    if(this.timerTicker)clearInterval(this.timerTicker);
    this.timerTicker=null;
    const root=this.shadowRoot;
    this.settingsReaders={};
    this.settingsFeedbackNodes={};
    root.replaceChildren();
    root.append(el('style','',style));
    const shell=el('main','shell');
    root.append(shell);
    const menu=button('☰',()=>this.dispatchEvent(new CustomEvent('hass-toggle-menu',{
      bubbles:true,composed:true
    })), 'menu');
    menu.setAttribute('aria-label','Seitenleiste öffnen');
    const brand=add(el('div','brand'),el('h1','','MATHEMARCH'),el('div','muted','by DODENA'));
    const reload=button('Aktualisieren',()=>this.load());
    reload.disabled=this.busy;
    add(shell,add(el('header','header'),menu,brand,reload));
    if(this.error)shell.append(el('div','alert',this.error));
    if(this.notice)shell.append(el('div','muted',this.notice));
    if(!this.data){
      shell.append(empty(this.busy?'Daten werden geladen …':'Keine Lerndaten verfügbar.'));
      return;
    }
    const data=this.data;
    const names=data.children.map(c=>[c.id,c.name]);
    const childSelection=select(names,this.child,v=>{
      this.child=v;
      this.clearSettingsState();
      this.notice='';
      this.exam='';
      this.subject='';
      this.offset=0;
      this.checkOffset=0;this.gradeOffset=0;this.schoolYear='';this.gradeEdit=null;
      this.data=null;
      this.load();
    });
    childSelection.disabled=this.busy;
    const tabs=['Übersicht','Lernplanung','Wochenplan','Lernjournal','Prüfungen','Noten','Bildschirmzeit',...(canManage(data)?['Lernkontrollen','Einstellungen']:[])];
    if(!tabs.includes(this.tab))this.tab='Übersicht';
    const nav=el('nav','nav');
    nav.setAttribute('aria-label','MATHEMARCH Bereiche');
    for(const tab of tabs){
      const control=button(tab,()=>{
        if(this.busy)return;
        this.tab=tab;
        this.render();
      },this.tab===tab?'active':'');
      control.disabled=this.busy;
      nav.append(control);
    }
    add(shell,add(el('div','controls'),label('Lernprofil',childSelection),this.busy?empty('Aktualisiere …'):null),nav);
    const content=el('div');
    shell.append(content);
    switch(this.tab){
      case 'Übersicht':this.overview(content,data);
      break;
      case 'Lernplanung':this.planning(content,data);
      break;
      case 'Wochenplan':this.weekPlan(content,data);
      break;
      case 'Noten':this.grades(content,data);
      break;
      case 'Lernkontrollen':this.controls(content,data);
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
    add(root,el('h2','top',`Heute, ${longDate(d.date)} · ${d.name}`),add(el('div','grid'),metric('Lernbudget',minute(d.plan.budget_minutes)),metric('Erfasst',minute(t.today)),metric('Offene Lernaufgaben',d.plan.confirmed_open_today),metric('Prüfungen',d.plan.upcoming_exams)));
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
    const timer=d.study_timer;
    if(timer){
      const session=card('Aktive Lernzeit');
      const clock=el('span','metric');
      const updateClock=()=>{
        const seconds=Math.max(0,Number(timer.seconds||0)+(timer.running_since==null?0:Math.floor(Date.now()/1000-timer.running_since)));
        clock.textContent=String(Math.floor(seconds/60)).padStart(2,'0')+':'+String(seconds%60).padStart(2,'0');
      };
      updateClock();
      if(timer.running_since!=null&&typeof setInterval==='function')this.timerTicker=setInterval(updateClock,1000);
      add(session,line(timer.running_since==null?'Pausiert':'Läuft'),clock,
        add(el('div','controls'),
          button(timer.running_since==null?'Fortsetzen':'Pausieren',()=>this.action(timer.running_since==null?'timer_resume':'timer_pause',{record:timer.record})),
          button('Beenden & abhaken',()=>this.action('timer_finish',{record:timer.record}),'primary'),
          button('Verwerfen',()=>this.action('timer_discard',{}))));
      tasks.append(session);
    }
    for(const a of d.tasks||[]){
      const row=line(a.title,`${a.due} · ${minute(a.minutes)}`);
      if(a.record&&!timer)add(row,add(el('div','controls'),
        button('Start',()=>this.action('timer_start',{record:a.record})),
        button('Erledigt',()=>this.action('complete_task',{record:a.record}))));
      tasks.append(row);
    }
    for(const a of d.fulfillment?.rows||[]){
      if(a.category==='homework'&&!a.completed_on&&['open','late','unknown'].includes(a.status)){
        const row=line(a.title,`${a.undated?'Ohne bestätigte Frist':a.due} · ${STATUS[a.status]}`);
        if(a.can_complete)row.append(button('Erledigt',()=>this.action('complete_homework',{id:a.id})));
        school.append(row);
      }
    }
    if(!d.tasks?.length)tasks.append(empty('Keine bestätigten offenen Lernaufgaben.'));
    const p6=card('phase6');
    if(!d.phase6_connected)p6.append(empty('Nicht verbunden.'));
    else if(d.phase6.status!=='available')p6.append(empty('Aktuelle Daten nicht verfügbar.'));
    else{
      const recommendations=d.phase6.recommendations||[];
      const reviews=d.phase6.plan||[];
      for(const r of recommendations){
        const assigned=reviews.find(p=>p.collection===r.collection);
        p6.append(line(r.title,`${assigned?.cards||0} offen · phase6 empfiehlt ${r.remaining_cards}`));
      }
      if(reviews.length)p6.append(line('Geplante Wiederholungszeit',minute(Math.ceil(reviews.reduce((n,r)=>n+r.estimated_seconds,0)/60))));
      if(!d.phase6.recommendations_complete)p6.append(empty('Tagesempfehlungen nicht vollständig verfügbar.'));
      else if(!recommendations.some(r=>r.remaining_cards>0))p6.append(empty('Tagesziel erfüllt oder keine Wiederholungen fällig.'));
      if(recommendations.some(r=>r.remaining_cards>(reviews.find(p=>p.collection===r.collection)?.cards||0))){
        p6.append(empty(d.plan?.rest_day?'Ruhetag – keine zusätzliche Lernaufgabe.':'Mehr passt heute nicht in die Lernzeit. Der Rest wird an den nächsten Tagen eingeteilt.'));
      }
    }
    add(grid,school,tasks,p6);
  }
  journal(root,d){
    const j=d.journal;
    add(root,add(el('div','grid'),metric('Heute',minute(j.totals.today)),metric('Diese Woche',minute(j.totals.week)),metric('Diesen Monat',minute(j.totals.month))));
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
      if(canManage(d)&&r.source==='manual'){
        add(row,button('Löschen',()=>{
          if(confirm('Manuellen Eintrag löschen?'))this.action('delete_study',{
            activity_id:r.activity_id
          });
        }));
      }
      if(canManage(d)&&r.source==='phase6'&&r.status==='completed'&&r.mapped_subject){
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
      if(e.grade?.grade!=null)c.append(line('Bewertung',gradeText(e.grade)));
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
      if(canManage(d)&&!e.archived){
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
  weekPlan(root,d){
    const c=card('Die nächsten sieben Tage');
    const days=d.preview?.days||[];
    c.append(empty('Vorschau – geschätzte Zeiten und mögliche Lernaufgaben, keine verbindliche Zuteilung.'));
    for(const r of days){
      const day=card(r.date);
      add(day,line(r.rest?'Ruhetag / Freistellung':'Lernbudget',minute(r.budget)),line('Schulzeit',minute(r.school_minutes)+(r.timetable_fallback?' · geschätzt':'')));
      for(const h of r.homework||[])day.append(line(h.title,minute(h.minutes)));
      for(const a of r.preparation||[])day.append(line(a.subject+' · Vorbereitung',minute(a.minutes)));
      if(r.phase6_cards!=null)day.append(line('phase6',r.phase6_cards+' Karten'+(r.phase6_minutes!=null?' · '+minute(r.phase6_minutes):'')));
      c.append(day);
    }
    if(!days.length)c.append(empty('Noch keine Vorschau verfügbar.'));
    root.append(c);
  }
  grades(root,d){
    const c=card('Rückmeldung zu vorbereiteten Prüfungen');
    c.append(empty('Die Rückmeldung zählt – nicht die Höhe der Note. Erziehungsberechtigte bestätigen die Eintragung.'));
    for(const row of d.fulfillment?.grades||[]){
      const item=card(row.subject+' · '+row.exam_date);
      add(item,line(STATUS[row.status]||row.status,row.due?'Frist: '+row.due:null));
      if(row.grade!=null)item.append(line('Bewertung',gradeText(row)));
      if(!['confirmed','excluded'].includes(row.status)){
        const grade=input('text',row.assessment?.original??row.grade??'','z. B. 2+, 2,5 oder 85');
        grade.maxLength=32;
        const scale=select(SCALE_OPTIONS,row.assessment?.scale??(row.grade!=null?'grade':row.scale??'grade'));
        const tools=add(el('div','controls'),label('Bewertungssystem',scale),label('Bewertung',grade),
          button('Note melden',()=>this.action('report_grade',{id:row.id,grade:grade.value,scale:scale.value})));
        if(canManage(d))add(tools,
          button('Bestätigen',()=>this.action('confirm_grade',{id:row.id,...(grade.value.trim()?{grade:grade.value,scale:scale.value}:{})}),'primary'),
          button('Zurückgegeben',()=>this.action('grade_returned',{id:row.id})),
          button('Noch nicht zurück',()=>this.action('grade_waiting',{id:row.id})),
          button('Nicht benotet',()=>this.action('grade_excluded',{id:row.id})));
        item.append(tools);
      }
      c.append(item);
    }
    if(!d.fulfillment?.grades?.length)c.append(empty('Keine Notenrückmeldungen offen oder erfasst.'));
    root.append(c);
    if(d.grade_book)this.gradeBook(root,d);
  }
  gradeBook(root,d){
    const b=d.grade_book,c=card('Notenbuch');
    const year=select((b.years||[]).map(y=>[y,y]),b.school_year,v=>{
      this.schoolYear=v;this.gradeOffset=0;this.gradeEdit=null;this.load();
    });
    add(c,label('Schuljahr',year),line('Durchschnitt',b.average==null?'—':String(b.average)));
    for(const [subject,info] of Object.entries(b.subjects||{})){
      const trend=Object.entries(info.trend||{}).map(([m,v])=>m+': '+v).join(' · ');
      c.append(line(subject,'Ø '+(info.average??'—')+' · Ziel '+(info.target??'—')+' · '+info.count+' Bewertung(en)'+(trend?' · '+trend:'')));
    }
    if(canManage(d)){
      const targetSubject=input('text','','Fach'),target=input('text','','z. B. 2+; 0 entfernt');
      const weightSubject=input('text','','Fach'),kind=select(GRADE_KINDS,'exam'),weight=input('text','','z. B. 2; 0 entfernt');
      add(c,add(el('div','controls'),label('Fach',targetSubject),label('Zielnote',target),
        button('Ziel speichern',()=>this.action('set_target',{subject:targetSubject.value,target:target.value}))),
        add(el('div','controls'),label('Fach',weightSubject),label('Typ',kind),label('Gewichtung',weight),
        button('Gewichtung speichern',()=>this.action('set_weight',{subject:weightSubject.value,kind:kind.value,weight:weight.value}))),
        ...Object.entries(b.weights||{}).map(([s,w])=>line(s+' · Gewichtung',Object.entries(w).map(([k,v])=>k+': '+v).join(' · '))),
        this.gradeEntryForm(d));
    }
    for(const row of b.entries||[]){
      const item=card(row.subject+' · '+row.date);
      add(item,line(GRADE_KINDS.find(([k])=>k===row.kind)?.[1]||row.kind,gradeText(row)),
        row.weight!=null?line('Individuelles Gewicht',String(row.weight)):null,
        row.assessment?.school?line('Schule / Niveau',row.assessment.school+' · '+row.assessment.level):null,
        row.exam?line('Prüfung',row.exam):null,row.note?line('Bemerkung',row.note):null);
      if(canManage(d)){
        const confirm=toggle(false);
        add(item,add(el('div','controls'),button('Bearbeiten',()=>{this.gradeEdit=row;this.render();}),
          label('Löschen bestätigen',confirm),button('Löschen',()=>{if(confirm.checked)this.action('delete_grade',{grade_id:row.id});})));
      }
      c.append(item);
    }
    if(!b.entries?.length)c.append(empty('Keine Bewertungen in diesem Schuljahr.'));
    if(b.count>100)c.append(this.pageControls(b.offset,b.count,v=>{this.gradeOffset=v;this.load();}));
    root.append(c);
  }
  gradeEntryForm(d){
    const row=this.gradeEdit||{};
    const form=card(row.id?'Bewertung bearbeiten':'Bewertung hinzufügen');
    const subject=input('text',row.subject||'','Fach');
    const date=input('date',row.date||d.date);
    const kind=select(GRADE_KINDS,row.kind||'exam');
    const scope=select(SCALE_OPTIONS,row.assessment?.scale??(row.id?'grade':d.grading?.policy?.scale??'grade'));
    const grade=input('text',row.assessment?.original??row.grade??'','z. B. 2− oder 85');
    const weight=input('text',row.weight??'','Optional');
    const exam=input('text',row.exam||'','Optional'),note=input('text',row.note||'','Optional');
    add(form,add(el('div','controls'),label('Fach',subject),label('Datum',date),label('Typ',kind),
      label('Bewertungssystem',scope),label('Bewertung',grade),label('Gewichtung',weight),label('Prüfung',exam),label('Bemerkung',note)),
      button('Bewertung speichern',()=>this.action(row.id?'update_grade':'add_grade',{
        ...(row.id?{grade_id:row.id}:{}),subject:subject.value,date:date.value,kind:kind.value,
        grade:grade.value,scale:scope.value,...(weight.value.trim()?{weight:weight.value}:{}),exam:exam.value,note:note.value
      }),'primary'),
      row.id?button('Bearbeitung abbrechen',()=>{this.gradeEdit=null;this.render();}):null);
    return form;
  }
  pageControls(offset,count,onPage){
    const previous=button('Zurück',()=>onPage(Math.max(0,offset-100)));
    previous.disabled=offset===0||this.busy;
    const next=button('Weiter',()=>onPage(offset+100));
    next.disabled=offset+100>=count||this.busy;
    return add(el('div','controls'),previous,empty((offset+1)+'–'+Math.min(count,offset+100)+' / '+count),next);
  }
  reviewForm(row,sample){
    const result=select(REVIEW,'confirmed');
    const reason=input('text','','Begründung / Beobachtung');
    reason.maxLength=240;
    const mastery=select([['unchecked','Nicht geprüft'],['secure','Sicher'],['practice','Üben'],['help','Hilfe nötig']],'unchecked');
    return add(el('div','controls'),label('Aufgabenerfüllung',result),label('Begründung',reason),
      sample?label('Verständnis',mastery):null,
      button('Speichern',()=>this.action(sample?'check_result':'parent_review',
        {id:row.id,result:result.value,reason:reason.value,...(sample?{mastery:mastery.value}:{})})));
  }
  controls(root,d){
    if(!canManage(d))return;
    const c=card('Offene Lernkontrollen');
    const checks=d.fulfillment?.checks||[];
    for(const row of checks.filter(r=>r.status==='pending')){
      const item=card(row.title);
      item.append(empty(row.requested+' · Offene Kontrolle'),this.reviewForm(row,true));
      c.append(item);
    }
    if(!checks.some(r=>r.status==='pending'))c.append(empty('Keine offene Lernkontrolle.'));
    const history=card('Abgeschlossene Lernkontrollen');
    const completed=d.fulfillment?.check_history??checks.filter(r=>r.status==='resolved');
    for(const row of completed){
      const item=card(row.title);
      add(item,line(REVIEW.find(([k])=>k===row.result)?.[1]||row.result,
        (row.resolved_at?new Date(row.resolved_at).toLocaleString('de-DE'):row.date||'Datum nicht dokumentiert')),
        line('Kontrolliert von',row.reviewer_name||'Nicht dokumentiert'),
        line('Verständnis',({secure:'Sicher',practice:'Üben',help:'Hilfe nötig',unchecked:'Nicht geprüft'})[row.mastery]||'—'),
        row.reason?line('Beobachtung',row.reason):null);
      history.append(item);
    }
    if(!completed.length)history.append(empty('Noch keine abgeschlossene Lernkontrolle.'));
    if(d.fulfillment?.check_count>100)history.append(this.pageControls(d.fulfillment.check_offset,d.fulfillment.check_count,v=>{this.checkOffset=v;this.load();}));
    const review=card('Aufgabennachweise überprüfen');
    for(const row of d.fulfillment?.rows||[]){
      const item=card(row.title);
      const status=row.exclusion==='completed_without_deadline'?'Erledigt, nicht zeitlich bewertbar'
        :row.completed_on&&row.status==='late'?'Verspätet erledigt'
        :row.completed_on&&row.status==='unknown'?'Erledigt, Zeitpunkt unklar':STATUS[row.status];
      add(item,empty(`${PARTS[row.category]} · ${row.undated?'Ohne bestätigte Frist':row.due} · ${status}`),
        row.review?empty('Elternbewertung: '+row.review.result+' · '+row.review.reason):null,this.reviewForm(row,false));
      review.append(item);
    }
    add(root,c,history,review);
  }
  screen(root,d){
    const s=d.screen_time;
    const c=card('Freie Bildschirmzeit · Vorwoche');
    add(c,el('div','metric',percent(s.weekly?.percent)),empty(s.enabled?'Übertragung an Family Link aktiv.':'Übertragung deaktiviert.'),
      empty(s.mode==='combined'?'Gesamterfüllung – automatische Berechnung und Übertragung.':'Berechnung aus phase6.'));
    if(s.weekly)add(c,el('div','muted',`${s.weekly.week_start} – ${s.weekly.week_end}`),bar(s.weekly.percent));
    if(s.excluded_days?.length)c.append(line('Von der Bewertung ausgeschlossen',s.excluded_days.join(', ')));
    if(s.weekly?.percent==null)c.append(empty('Kein vollständiger Wochenfortschritt verfügbar. Ohne vollständige Daten werden keine neuen Limits übertragen.'));
    for(const reason of s.blockers||[])c.append(empty(reason));
    const receipts=s.receipt?.days||{};
    const confirmed=Object.values(receipts).filter(r=>r.status==='confirmed').length;
    if(Object.keys(receipts).length){
      c.append(empty(`Übertragung für diese Vorwoche: ${confirmed} von 7 Tagen bestätigt (${percent(s.receipt.percent)} als Berechnungsgrundlage).`));
      const model=s.receipt.mode==='combined'?'Gesamterfüllung':s.receipt.mode==='phase6'?'Nur phase6':'Nicht dokumentiert (ältere Übertragung)';
      c.append(line('Modell der Übertragung',model));
      if(s.receipt.recorded_at)c.append(line('Erster Übertragungsversuch',s.receipt.recorded_at));
      if(s.receipt.manual)c.append(line('Übertragungsart','Manuelle Neuberechnung'));
      if(s.receipt.excluded_days?.length)c.append(line('Bei der Übertragung ausgeschlossen',s.receipt.excluded_days.join(', ')));
    }else if(s.enabled){
      c.append(empty('Automatische Übertragung montags ab 05:00 Uhr bei vollständigen Daten und gültigen Zielen.'));
    }
    const overview=card('Aufgabenerfüllung · Vorwoche');
    for(const [key,r] of Object.entries(d.fulfillment?.weekly?.components||{})){
      overview.append(line(PARTS[key],r.status==='unknown'?'Daten fehlen':r.status==='excluded'?'Nicht relevant':percent(r.percent)+' · Gewicht '+r.weight+' %'));
    }
    if(s.days||Object.keys(receipts).length){
      const table=el('table');
      const h=el('tr');
      for(const a of ['Tag','Grundzeit','Berechnet','Übertragung bestätigt'])h.append(el('th','',a));
      table.append(h);
      const rows=s.days||Object.keys(WEEKDAYS).map(day=>({day}));
      for(const r of rows){
        const tr=el('tr');
        const receipt=receipts[r.day];
        const status=receipt?.status==='confirmed'?minute(receipt.minutes):receipt?'Nicht bestätigt':'—';
        for(const v of [WEEKDAYS[r.day],r.base==null?'—':minute(r.base),r.minutes==null?'—':minute(r.minutes),status])tr.append(el('td','',v));
        table.append(tr);
      }
      c.append(add(el('div','tablewrap'),table));
    }
    add(root,c,overview);
    if(canManage(d)&&s.review)this.weekReview(root,s);
  }
  weekReview(root,s){
    const review=s.review;
    const c=card('Vorwoche korrigieren');
    c.append(empty('Tage auswählen, die für dieses Kind nicht gewertet werden sollen. Die Korrektur gilt nur für die angezeigte Vorwoche und alle Lernkategorien. Die Lerndaten bleiben erhalten.'));
    const controls=el('div','controls');
    const fields=review.days.map((date,index)=>{
      const field=toggle(review.excluded_days.includes(date));
      field.disabled=this.busy;
      const title=Object.values(WEEKDAYS)[index]+' · '+date.split('-').reverse().join('.');
      controls.append(label(title,field));
      return [date,field];
    });
    c.append(controls);
    if(review.manual)c.append(empty('Die manuelle Auswahl ist gespeichert. Änderungen werden erst durch erneutes Auslösen übernommen.'));
    c.append(empty('Neuberechnung und Übertragung ersetzen bereits bestätigte Wochenlimits. Fehlende Nachweise der verbleibenden Tage werden nicht als erledigt gewertet.'));
    const apply=button('Neu berechnen und übertragen',()=>this.action('recalculate_week',{
      week_start:review.week_start,excluded_days:fields.filter(([,field])=>field.checked).map(([date])=>date)
    }),'primary');
    apply.disabled=this.busy;
    c.append(apply);
    root.append(c);
  }
  settings(root,d){
    if(!canManage(d))return;
    const settings=d.settings||{};
    if(d.admin){
      const c=card('Datenquellen & Benutzer');
      add(c,line('phase6',d.phase6_connected?'Verbunden':'Nicht verbunden'),empty('Schulquelle, Lernprofil, HA-Benutzer, Erziehungsberechtigte und Push-Ziele in den Integrationsoptionen zuordnen.'));
      const link=el('a','','Zu Geräte & Dienste');link.href='/config/integrations';c.append(link);root.append(c);
    }
    if(!settings.advanced)return;
    this.learningSettings(root,settings);
    this.gradingSettings(root,settings);
    this.notificationSettings(root,settings);
    if(d.admin){this.screenSettings(root,settings);this.signalSettings(root,settings);}

  }
  learningSettings(root,settings){
    const cfg=settings.advanced,p=settings.profile;
    const c=card('Lernbudget & Aufgabenerfüllung');
    const school=select([['unknown','Unbekannt'],['primary','Grundschule'],['basic','Haupt- / Werkrealschule'],['intermediate','Realschule'],['community','Gemeinschaftsschule'],['gymnasium','Gymnasium'],['vocational_gymnasium','Berufliches Gymnasium'],['other','Andere']],p.school_type??'unknown');
    const level=select([['auto','Automatisch'],['G','G'],['M','M'],['E','E'],['primary','Grundschule'],['upper','Oberstufe']],p.education_level??'auto');
    const year=numericInput(p.grade_year??0,0,13),override=numericInput(p.budget_override??0,0,180);
    const strategy=select([['flexible','Flexibel'],['strict','Strikt']],p.budget_strategy??'flexible');
    const rest=select([['auto','Automatisch'],['saturday','Samstag'],['sunday','Sonntag'],['none','Kein fester Ruhetag']],p.rest_day??'auto');
    const subjects=el('textarea');subjects.value=p.subject_levels_text||'';subjects.rows=3;
    const untaken=el('textarea');untaken.value=p.untaken_subjects||'';untaken.rows=3;
    const gradePlanning=toggle(p.grade_planning),adaptive=toggle(cfg.adaptive_budget),mode=select([['phase6','Nur phase6'],['combined','Gesamterfüllung (automatisch)']],cfg.mode);
    const weights={};
    const weightForm=el('div','controls');
    for(const [k,v] of Object.entries(cfg.weights)){weights[k]=numericInput(v,0,100);weightForm.append(label(PARTS[k]+' %',weights[k]));}
    const samples=numericInput(cfg.samples,0,5),remind=toggle(cfg.grade_reminders),child=numericInput(cfg.child_reminder_days,1,30),parent=numericInput(cfg.parent_reminder_days,1,60),grace=numericInput(cfg.grade_grace_days,1,30),report=toggle(cfg.weekly_report);
    const exceptions=el('textarea');exceptions.rows=3;exceptions.value=cfg.exceptions.map(x=>[x.start,x.end,x.kind].join(';')).join('\n');
    this.trackSettings('save_settings',{school,level,year,override,strategy,rest,subjects,untaken,gradePlanning,adaptive,mode,...weights,
      samples,remind,child,parent,grace,report,exceptions});
    add(c,add(el('div','controls'),label('Schulform',school),label('Niveau',level),label('Klasse (0 = automatisch)',year),label('Minuten-Vorgabe (0 = automatisch)',override),label('Budgetstrategie',strategy),label('Ruhetag',rest),label('Fachniveau (z. B. Mathe=E)',subjects),label('Nicht belegte Fächer (Komma)',untaken),label('Automatisches Budget',adaptive),label('Noten bei Lernplanung berücksichtigen',gradePlanning),label('Bildschirmzeit-Modell',mode)),
      empty('Gewichte zusammen 100 %. Nicht relevante Kategorien werden herausgerechnet; unklare Daten verhindern die automatische Übertragung. Ferien (holiday) sind schulfrei, keine Lernbefreiung; illness/excused sind Lernbefreiungen.'),
      weightForm,add(el('div','controls'),label('Lernkontrollen pro Woche',samples),label('Notenerinnerungen',remind),label('Kind nach Tagen',child),label('Eltern nach Tagen',parent),label('Frist nach Rückgabe (Tage)',grace),label('Wochenbericht an Eltern',report),label('Ausnahmen: Start;Ende;holiday/illness/excused',exceptions)),
      this.settingsButton('Lerneinstellungen speichern','save_settings',()=>({
        school_type:school.value,education_level:level.value,grade_planning:gradePlanning.checked,grade_year:settingNumber(year),budget_override:settingNumber(override),budget_strategy:strategy.value,rest_day:rest.value,subject_levels_text:subjects.value,untaken_subjects:untaken.value,
        advanced:{mode:mode.value,weights:Object.fromEntries(Object.entries(weights).map(([k,v])=>[k,settingNumber(v)])),samples:settingNumber(samples),grade_reminders:remind.checked,child_reminder_days:settingNumber(child),parent_reminder_days:settingNumber(parent),grade_grace_days:settingNumber(grace),weekly_report:report.checked,adaptive_budget:adaptive.checked,exceptions:exceptions.value.split('\n').filter(x=>x.trim()).map(x=>{const [start,end,kind]=x.split(';').map(v=>v.trim());return {start,end,kind};})}
      })),this.settingsFeedback('save_settings'));
    root.append(c);
  }
  gradingSettings(root,settings){
    const c=card('Bewertungssystem der Schule');
    const name=input('text',settings.grading_school||'','Name der Schule');
    name.maxLength=100;
    const existing=select([['','Vorhandene Schule wählen'],...(settings.grading_schools||[]).map(n=>[n,n])],'',v=>{if(v){name.value=v;name.dispatchEvent(new Event('input'));}});
    this.trackSettings('assign_grading_school',{name});
    add(c,empty('Lernprofile mit demselben Schulnamen verwenden denselben Bewertungsschlüssel.'),
      add(el('div','controls'),label('Schule',name),label('Vorhandene Schule',existing)),
      this.settingsButton('Schule zuordnen','assign_grading_school',()=>({school:name.value})),
      this.settingsFeedback('assign_grading_school'));
    if(settings.grading_school&&settings.grading_policy){
      const p=settings.grading_policy;
      const scale=select(SCALE_OPTIONS,p.scale);
      const trend=numericInput(p.trend_step,0,.5,.1);
      const bands=el('textarea');bands.rows=6;bands.value=(p.point_bands||[]).map(([m,v])=>m+'='+v).join('\n');
      bands.placeholder='Leer = offizieller IHK-Schlüssel';
      const overrides=el('textarea');overrides.rows=4;
      overrides.value=p.overrides?.length?JSON.stringify(p.overrides,null,2):'';
      this.trackSettings('save_grading_policy',{scale,trend,bands,overrides});
      const advanced=el('details');advanced.append(el('summary','','Optionale Fach- und Niveau-Regeln'));
      add(advanced,empty('JSON-Liste, z. B. [{"subject":"Mathe","level":"E","scale":"points"}]. Optionale Felder: trend_step und point_bands. Leere Liste = keine Abweichungen.'),
        label('Abweichende Regeln',overrides));
      add(c,add(el('div','controls'),label('Standardbewertung',scale),label('Notentendenz ±',trend)),
        empty('IHK ist Standard: 100 → 1,0 · 90 → 1,6 · 80 → 2,5 · 70 → 3,2 · 50 → 4,4. Eigene Mindestpunktgrenzen: je Zeile Mindestpunkte=Note, einschließlich 0.'),
        label('Eigener Punkteschlüssel (optional)',bands),advanced,
        this.settingsButton('Bewertungsschlüssel speichern','save_grading_policy',()=>{
          let rules;try{rules=overrides.value.trim()?JSON.parse(overrides.value):[];}catch{rules=null;}
          return {school:settings.grading_school,policy:{scale:scale.value,trend_step:settingNumber(trend),
            point_bands:bands.value.split('\n').filter(l=>l.trim()).map(l=>l.split('=').map(v=>v.trim())),
            overrides:rules}};
        }),this.settingsFeedback('save_grading_policy'));
    }
    root.append(c);
  }
  screenSettings(root,settings){
    const c=card('Family Link · Freie Bildschirmzeit'),s=settings.screen||{};
    const enabled=toggle(s.enabled),confirm=toggle(s.confirm_minutes),low=numericInput(s.minimum??0,0,1440,5),high=numericInput(s.maximum??1440,0,1440,5);
    const targets={},bases={};
    c.append(label('Automatische Übertragung',enabled));
    for(const [d,title] of Object.entries(WEEKDAYS)){
      targets[d]=input('text',s.targets?.[d]||'','number.…');bases[d]=numericInput(s.bases?.[d]??0,0,1440);
      // A changed target mapping needs explicit confirmation again.
      targets[d].addEventListener('input',()=>{confirm.checked=false;});
      c.append(add(el('div','controls'),label(title+' · Entität',targets[d]),label('Grundzeit (min)',bases[d])));
    }
    this.trackSettings('save_screen',{enabled,confirm,low,high,
      ...Object.fromEntries(Object.entries(targets).map(([k,v])=>['target_'+k,v])),
      ...Object.fromEntries(Object.entries(bases).map(([k,v])=>['base_'+k,v]))});
    add(c,add(el('div','controls'),label('Minimum',low),label('Maximum',high),label('Ich bestätige sieben freie Bildschirmzeit-Entitäten in Minuten',confirm)),
      empty('Gespeicherter Status: '+(s.enabled?'Automatische Übertragung aktiv':'Automatische Übertragung deaktiviert')+
        (s.confirm_minutes?' · Entitäten bestätigt':' · Entitäten nicht bestätigt')),
      this.settingsButton('Bildschirmzeit speichern','save_screen',()=>({enabled:enabled.checked,
        targets:Object.fromEntries(Object.entries(targets).map(([k,v])=>[k,v.value])),
        bases:Object.fromEntries(Object.entries(bases).map(([k,v])=>[k,settingNumber(v)])),
        minimum:settingNumber(low),maximum:settingNumber(high),confirm_minutes:confirm.checked})),
      this.settingsFeedback('save_screen'));
    root.append(c);
  }
  signalSettings(root,settings){
    const c=card('Signal · Persönliche Benachrichtigungen');
    const modes=[['app','Companion App'],['signal','Signal'],['both','Beide']];
    const cfg=settings.signal||{},family=settings.signal_parents||{};
    const channel=select(modes,cfg.mode||'app');
    const phone=input('tel',cfg.phone||'','+49…');
    phone.autocomplete='off';
    phone.maxLength=40;
    const persons=[['','– keine –'],...Object.values(this._hass.states).filter(s=>s.entity_id.startsWith('person.'))
      .map(s=>[s.entity_id,s.attributes.friendly_name||s.entity_id])];
    const parents=Array.from({length:Math.min(20,Math.max(2,(family.phones||[]).length+1))},(_,i)=>{
      const number=input('tel',family.phones?.[i]||'','+49…');
      number.autocomplete='off';
      number.maxLength=40;
      return {number,person:select(persons,family.people?.[i]||'')};
    });
    const leading=select(persons,family.leading||'');
    const parentChannel=select(modes,family.mode||'app');
    this.trackSettings('save_signal',{channel,phone});
    this.trackSettings('save_signal_parents',{parentChannel,leading,
      ...Object.fromEntries(parents.flatMap((p,i)=>[['number'+i,p.number],['person'+i,p.person]]))});
    const entered=()=>parents.filter(p=>p.number.value.trim());
    add(c,empty(settings.signal_available?'Signal-Dienst verfügbar.':'Signal-Dienst notify.signal nicht verfügbar.'),
      empty('Signal versendet Textnachrichten; interaktive Lernfeedback-Schaltflächen benötigen die Companion App. Bei Signal-only sind diese App-Abfragen pausiert.'),
      add(el('div','controls'),label('Kanal für dieses Kind',channel),label('Signal-Telefonnummer',phone)),
      this.settingsButton('Signal für Kind speichern','save_signal',()=>({mode:channel.value,phone:phone.value})),
      this.settingsFeedback('save_signal'),
      button('Testnachricht an Kind',()=>this.action('test_signal',{recipient:'child'})),
      empty('Eltern · gemeinsame Einstellungen'),
      add(el('div','controls'),label('Kanal für Eltern',parentChannel)),
      ...parents.map((p,i)=>add(el('div','controls'),label(`Elternteil ${i+1}: Signal-Telefonnummer`,p.number),label('Person in Home Assistant',p.person))),
      add(el('div','controls'),label('Führendes Elternteil',leading)),
      empty('Lernkontrollen bekommt das führende Elternteil, wenn es zu Hause ist, sonst das andere. Ist niemand zu Hause, bekommen sie beide. Ohne Personen gehen sie an alle Eltern.'),
      this.settingsButton('Signal für Eltern speichern','save_signal_parents',()=>({mode:parentChannel.value,phones:entered().map(p=>p.number.value.trim()),people:entered().map(p=>p.person.value),leading:leading.value})),
      this.settingsFeedback('save_signal_parents'),
      button('Testnachrichten an Eltern',()=>this.action('test_signal',{recipient:'parents'})),
      empty('Testnachrichten verwenden ausschließlich bereits gespeicherte und aktivierte Empfänger (höchstens eine je Minute).'));
    root.append(c);
  }

  notificationSettings(root,settings){
    const c=card('Benachrichtigungen für die Familie');
    const names={exam_reminders:'Prüfungserinnerungen',remind_children:'Kinder erinnern',remind_parents:'Eltern erinnern',after_school_summary:'Nachmittagsübersicht',evening_children:'Abends an Kinder',evening_parents:'Abends an Eltern',positive_summary:'Positive Rückmeldung',reminder_days:'Erinnerungstage',reminder_time:'Erinnerungszeit',evening_time:'Abendzeit'};
    const fields={};
    for(const [k,v] of Object.entries(settings.notifications||{})){
      fields[k]=typeof v==='boolean'?toggle(v):input('text',v);
      c.append(label(names[k]||k,fields[k]));
    }
    this.trackSettings('save_notifications',fields);
    add(c,this.settingsButton('Benachrichtigungen speichern','save_notifications',()=>({
      notifications:Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.type==='checkbox'?v.checked:v.value]))
    })),this.settingsFeedback('save_notifications'));
    root.append(c);
  }
}
if(!customElements.get('dodena-mathemarch-panel'))customElements.define('dodena-mathemarch-panel',MathemarchPanel);
