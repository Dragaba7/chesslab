"use strict";

const $ = id => document.getElementById(id);
const hidden = (id, value) => $(id).toggleAttribute("hidden", value);
const pieceNames = {k:"king",q:"queen",r:"rook",b:"bishop",n:"knight",p:"pawn"};
const files = "abcdefgh";
const state = {config:null,position:null,rootFen:"",history:[],fullHistory:[],ply:0,flipped:false,
  editing:false,freeMove:true,editUndo:[],pendingEdit:null,brush:null,selected:null,focus:"e2",engine:"SacrificeMonster",sequence:0,
  analysisGeneration:0,job:null,result:null,running:false,positionBusy:false,pollTimer:null,drag:null,
  suppressClick:0,saved:[],savingTab:false,evalScore:{percent:50,text:"Equal",fen:""},evalTimer:null,ideas:[],ideaHidden:false,tab:"history"};
let toastTimer;

function escapeHTML(value) {
  return String(value).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
}
function pieceURL(piece) { return `/pieces/${piece === piece.toUpperCase() ? "w" : "b"}${piece.toLowerCase()}.svg`; }
function pieceDescription(piece) { return `${piece === piece.toUpperCase() ? "white" : "black"} ${pieceNames[piece.toLowerCase()]}`; }
function toast(text, error=false) {
  $("toast").textContent=text; $("toast").classList.toggle("error",error); hidden("toast",false);
  clearTimeout(toastTimer); toastTimer=setTimeout(()=>hidden("toast",true),4500);
}
async function api(path, data) {
  const options = data === undefined ? {} : {method:"POST", headers:{"Content-Type":"application/json","X-ChessLab-Token":state.config?.token || ""},body:JSON.stringify(data)};
  let response;
  try { response=await fetch(path,options); } catch { throw new Error("Chess Lab is not connected. Open the app again to reconnect."); }
  const value=await response.json();
  if(!response.ok) throw new Error(value.error || "This action could not be completed.");
  return value;
}
function remember() {
  if(!state.config || !state.position) return;
  try { localStorage.setItem("chesslab.session.v1",JSON.stringify({root_fen:state.rootFen,moves:state.history,ply:state.ply,flipped:state.flipped,engine:state.engine,
    mode:state.editing?"setup":state.freeMove?"free":"play",seconds:$("think-time").value,aggression:$("aggression").value,elo:$("elo").value,threads:$("threads").value,hash:$("hash").value})); } catch { /* Storage can be unavailable in private browsing. */ }
}
function cancelAnalysis(clear=true) {
  state.analysisGeneration++;
  archiveIdea(state.result);
  const job=state.job; state.job=null; state.running=false;
  clearTimeout(state.pollTimer);
  if(job) api(`/api/analysis/${job}/stop`,{}).catch(()=>{});
  hidden("stop",true);hidden("calculate",false);hidden("search-progress",true);
  if(clear) {state.result=null; renderResult(null);}
  updateCalculate();
}
async function loadPosition(rootFen,moves=[],keepFuture=false,keepEdits=false) {
  const sequence=++state.sequence;
  cancelAnalysis();state.positionBusy=true;state.selected=null;updateCalculate();
  try {
    const position=await api("/api/position",{root_fen:rootFen,moves});
    if(sequence!==state.sequence) return;
    state.position=position;state.rootFen=position.root_fen;state.ply=moves.length;
    if(!keepFuture) {state.history=[...position.moves];state.fullHistory=position.history;}
    if(!keepEdits)state.editUndo=[];
    if(!position.valid && !state.freeMove) state.editing=true;
    renderPosition();remember();requestEval();return true;
  } catch(error) { if(sequence===state.sequence) toast(error.message,true); }
  finally {if(sequence===state.sequence) {state.positionBusy=false;updateCalculate();}}
}
function updateCalculate() {
  $("calculate").disabled=!state.position?.valid || state.position?.game_over || state.positionBusy || state.running;
}
function squareAt(row,col) {
  return files[state.flipped ? 7-col : col] + (state.flipped ? row+1 : 8-row);
}
function centerOf(square) {
  const file=files.indexOf(square[0]),rank=Number(square[1])-1;
  return [(state.flipped?7-file:file)*100+50,(state.flipped?rank:7-rank)*100+50];
}
function renderBoard() {
  if(!state.position) return;
  const {pieces,legal_moves,check}=state.position;
  const last=state.position.moves.at(-1);
  let html="";
  for(let row=0;row<8;row++) for(let col=0;col<8;col++) {
    const sq=squareAt(row,col),piece=pieces[sq];
    const legal=state.selected && !state.editing && !state.freeMove && legal_moves.some(m=>m.from===state.selected && m.to===sq);
    const dark=(files.indexOf(sq[0])+Number(sq[1]))%2===1;
    const classes=["square",dark?"dark":"",state.selected===sq?"selected":"",last&&(last.slice(0,2)===sq||last.slice(2,4)===sq)?"last":"",legal?"legal":"",legal&&piece?"capture":"",check===sq?"check":""].filter(Boolean).join(" ");
    html+=`<button class="${classes}" data-square="${sq}" tabindex="${state.focus===sq?0:-1}" aria-label="${sq}, ${piece?pieceDescription(piece):"empty square"}">${piece?`<img src="${pieceURL(piece)}" alt="" draggable="false">`:""}${col===0?`<span class="coordinate rank-coordinate">${sq[1]}</span>`:""}${row===7?`<span class="coordinate file-coordinate">${sq[0]}</span>`:""}</button>`;
  }
  $("board").innerHTML=html;
  $("eval-rail").classList.toggle("flipped",state.flipped);
  $("top-player").textContent=state.flipped?"White":"Black";
  $("bottom-player").textContent=state.flipped?"Black":"White";
  document.querySelector(".player-strip .player-disc").className=`player-disc ${state.flipped?"white-disc":"black-disc"}`;
  document.querySelector(".bottom-player .player-disc").className=`player-disc ${state.flipped?"black-disc":"white-disc"}`;
  hidden("black-turn",state.position.turn!==(state.flipped?"w":"b"));
  hidden("white-turn",state.position.turn!==(state.flipped?"b":"w"));
  renderArrow();
}
function placeArrow(id,move) {
  const arrow=$(id);arrow.toggleAttribute("hidden",!move);
  if(move) {const [x1,y1]=centerOf(move.slice(0,2));const [x2,y2]=centerOf(move.slice(2,4));arrow.setAttribute("x1",x1);arrow.setAttribute("y1",y1);arrow.setAttribute("x2",x2);arrow.setAttribute("y2",y2);}
}
function renderArrow() {
  const move=state.result?.best_move || (state.running ? state.result?.pv?.[0]?.uci : null);
  placeArrow("best-arrow",move);
  const others=state.result?topLines(state.result).slice(1).map(l=>l.pv[0]?.uci).filter(m=>m&&m!==move):[];
  placeArrow("alt-arrow-2",others[0]);placeArrow("alt-arrow-3",others[1]);
}
/* Top three moves: the engine's own choice first, then its runner-ups. */
function lineScore(line,fen) {
  const sign=String(fen||"").split(" ")[1]==="b"?-1:1;
  if(line.mate!==null&&line.mate!==undefined){const m=line.mate*sign;return `${m<0?"−":""}#${Math.abs(line.mate)}`;}
  if(line.cp!==null&&line.cp!==undefined){const v=line.cp*sign/100;return (v>=0?"+":"−")+Math.abs(v).toFixed(2);}
  return "";
}
function topLines(result) {
  let lines=(result.lines||[]).filter(l=>l.pv?.length).map(l=>({...l,score:lineScore(l,result.fen)}));
  const pick=result.best_move;
  if(pick) {
    // An Elo-limited engine may pick one of its runner-ups; show its actual pick first.
    const index=lines.findIndex(l=>l.pv[0].uci===pick);
    const chosen=index>=0?lines.splice(index,1)[0]:{pv:result.pv?.length&&result.pv[0].uci===pick?result.pv:[{uci:pick,san:result.best_san,number:0,color:"w"}],score:lineScore(result,result.fen)};
    lines=[chosen,...lines];
  } else if(!lines.length && result.pv?.length) lines=[{pv:result.pv,score:lineScore(result,result.fen)}];
  return lines.slice(0,3);
}
function shortLine(pv,count=5) {
  return pv.slice(0,count).map((p,i)=>`${p.color==="w"||i===0?`<span class="ply-number">${p.number}${p.color==="w"?".":"…"}</span>`:""}${escapeHTML(p.san)}`).join(" ")+(pv.length>count?" …":"");
}
function renderTopLines(result) {
  const lines=topLines(result),limited=result.engine==="Engine1700";
  $("top-lines").innerHTML=lines.length?lines.map((l,i)=>{
    const legal=!state.running&&state.position?.legal_moves?.some(m=>m.uci===l.pv[0].uci)&&result.fen===state.position.fen;
    const tag=i===0?`<span class="line-tag">${limited?"its pick":"its choice"}</span>`:"";
    return `<button class="top-line rank-${i+1}" ${legal?`data-line-uci="${escapeHTML(l.pv[0].uci)}"`:"disabled"}><span class="line-rank">${i+1}</span><span class="line-main"><strong>${escapeHTML(l.pv[0].san)}</strong>${tag}<small>${shortLine(l.pv.slice(1),4)}</small></span><span class="line-score">${escapeHTML(l.score||"")}</span></button>`;
  }).join(""):'<span class="setting-note">Waiting for the engine’s candidates…</span>';
}
function renderPosition() {
  const position=state.position;if(!position)return;
  $("fen").value=position.fen;
  $("position-label").textContent=position.status;
  $("position-status").classList.toggle("invalid",!position.valid);
  $("move-counter").textContent=state.ply?`Move ${position.fen.split(" ")[5]} · ${state.ply}/${state.history.length} plies`:state.rootFen===state.config.start_fen?"Starting position":`Custom position · move ${position.fen.split(" ")[5]}`;
  document.querySelectorAll('input[name="turn"]').forEach(input=>input.checked=input.value===position.turn);
  const rights=position.fen.split(" ")[2];
  document.querySelectorAll("[data-castle]").forEach(input=>input.checked=rights.includes(input.dataset.castle));
  $("first").disabled=$("previous").disabled=state.ply===0;
  $("last").disabled=$("next").disabled=state.ply>=state.history.length;
  $("undo-edit").disabled=state.editUndo.length===0;
  renderMode();renderBoard();renderHistory();renderIdea();updateCalculate();
}
function renderMode() {
  const play=!state.editing&&!state.freeMove;
  $("play-mode").classList.toggle("selected",play);$("play-mode").setAttribute("aria-pressed",String(play));
  $("free-mode").classList.toggle("selected",state.freeMove&&!state.editing);$("free-mode").setAttribute("aria-pressed",String(state.freeMove&&!state.editing));
  $("edit-mode").classList.toggle("selected",state.editing);$("edit-mode").setAttribute("aria-pressed",String(state.editing));
  $("mode-hint").textContent=state.editing?"Place, move, or erase pieces to build your position. Set the side to move before calculating.":state.freeMove?"Move either color as often as you like. Set “Side to move” before calculating.":"Normal chess rules and alternating turns. Switch to Move either side for free analysis.";
  hidden("palette",false);
  document.querySelectorAll(".palette-piece").forEach(button=>button.classList.toggle("active",state.brush===button.dataset.piece));
  $("erase").classList.toggle("active",state.brush==="erase");$("move-tool").classList.toggle("active",state.brush===null);
}
function renderHistory() {
  $("history-count").textContent=state.history.length;
  if(!state.fullHistory.length) {$("history-panel").innerHTML='<p class="empty-history">Your moves will appear here. Click a piece, then its destination.</p>';return;}
  $("history-panel").innerHTML=state.fullHistory.map((move,i)=>`<button class="history-move ${i===state.ply-1?"current":""}" data-ply="${i+1}" aria-label="Position after ${move.number}${move.color==="w"?".":"..."} ${escapeHTML(move.san)}"><span class="number">${move.number}${move.color==="w"?".":"…"}</span>${escapeHTML(move.san)}</button>`).join("");
}
function setBoardMode(mode) {
  if(mode==="play" && !state.position.valid) {toast(state.position.status,true);return;}
  cancelAnalysis();state.editing=mode==="setup";state.freeMove=mode==="free";state.brush=null;state.selected=null;renderMode();renderBoard();remember();
  if(state.editing) toast("Place pieces from the palette, drag either color, or select Erase.");
}
function fenFromPieces(pieces) {
  let rows=[];
  for(let rank=8;rank>=1;rank--) {
    let row="",empty=0;
    for(const file of files) {const piece=pieces[file+rank];if(piece){if(empty)row+=empty;empty=0;row+=piece;}else empty++;}
    if(empty)row+=empty;rows.push(row);
  }
  const old=state.position.fen.split(" ");
  return `${rows.join("/")} ${old[1]} ${old[2]} - 0 ${old[5]}`;
}
async function editPiece(from,to,symbol) {
  if(state.positionBusy)return;
  const pieces={...state.position.pieces};
  if(from===to && from)return;
  if(state.freeMove && from && to && pieces[to]) {
    if((pieces[to]===pieces[to].toUpperCase())===(symbol===symbol.toUpperCase())) {toast("Choose an empty square or an opposing piece.");return;}
    if(pieces[to].toLowerCase()==="k") {toast("Move the king instead of capturing it.");return;}
  }
  if(state.freeMove && from && to && symbol.toLowerCase()==="p" && (to[1]==="1"||to[1]==="8")) {
    state.pendingEdit={from,to};
    $("promotion-pieces").innerHTML=["q","r","b","n"].map(p=>`<button data-edit-promotion="${symbol===symbol.toUpperCase()?p.toUpperCase():p}" aria-label="Promote to ${pieceNames[p]}"><img alt="" src="${pieceURL(symbol===symbol.toUpperCase()?p.toUpperCase():p)}"></button>`).join("");
    $("promotion-dialog").showModal();return;
  }
  const previous={rootFen:state.rootFen,moves:state.history.slice(0,state.ply)};
  if(from)delete pieces[from];
  if(to) {if(symbol && symbol!=="erase")pieces[to]=symbol;else delete pieces[to];}
  if(await loadPosition(fenFromPieces(pieces),[],false,true)) {
    state.editUndo.push(previous);state.editUndo=state.editUndo.slice(-100);$("undo-edit").disabled=false;
  }
}
async function undoEdit() {
  if(state.positionBusy || !state.editUndo.length)return;
  const previous=state.editUndo.pop();
  if(!await loadPosition(previous.rootFen,previous.moves,false,true))state.editUndo.push(previous);
  $("undo-edit").disabled=state.editUndo.length===0;
}
function focusSquare(square) {
  state.focus=square;
  const button=document.querySelector(`[data-square="${square}"]`);
  if(button) {document.querySelectorAll(".square").forEach(x=>x.tabIndex=-1);button.tabIndex=0;button.focus({preventScroll:true});}
}
async function attemptMove(from,to) {
  if(state.positionBusy)return;
  const candidates=state.position.legal_moves.filter(m=>m.from===from&&m.to===to);
  if(!candidates.length) {toast("That move isn't legal in this position.");state.selected=null;renderBoard();return;}
  if(candidates.length>1) {
    state.pendingEdit=null;
    $("promotion-pieces").innerHTML=candidates.map(m=>`<button data-promotion="${m.uci}" aria-label="Promote to ${pieceNames[m.promotion]}"><img alt="" src="${pieceURL(state.position.turn==="w"?m.promotion.toUpperCase():m.promotion)}"></button>`).join("");
    $("promotion-dialog").showModal();return;
  }
  await playUci(candidates[0].uci);
}
async function playUci(uci) {
  $("promotion-dialog").close();state.selected=null;
  await loadPosition(state.rootFen,[...state.history.slice(0,state.ply),uci]);
}
function onSquare(square) {
  if(state.positionBusy || !state.position)return;
  state.focus=square;
  const piece=state.position.pieces[square];
  if(state.editing || state.freeMove) {
    if(state.editing && state.brush!==null){editPiece(null,square,state.brush);return;}
    const selected=state.position.pieces[state.selected];
    const sameColor=piece && selected && (piece===piece.toUpperCase())===(selected===selected.toUpperCase());
    if(state.selected && state.selected!==square && (state.editing||!sameColor)) {editPiece(state.selected,square,selected);return;}
    state.selected=state.selected===square?null:(piece?square:null);renderBoard();focusSquare(square);return;
  }
  const ours=piece && (piece===piece.toUpperCase())===(state.position.turn==="w");
  if(state.selected && state.selected!==square && !ours) {attemptMove(state.selected,square);return;}
  state.selected=ours && state.selected!==square?square:null;renderBoard();focusSquare(square);
}
function dragStart(event) {
  if(event.button!==0 || state.positionBusy || !state.position)return;
  const square=event.target.closest("[data-square]");
  const palette=event.target.closest("[data-piece]");
  const symbol=palette?.dataset.piece || (square ? state.position.pieces[square.dataset.square]:null);
  if(!symbol)return;
  if(palette){cancelAnalysis();state.editing=true;state.freeMove=false;state.selected=null;renderMode();remember();}
  if(!state.editing && !state.freeMove && ((symbol===symbol.toUpperCase())!==(state.position.turn==="w")))return;
  state.drag={from:square?.dataset.square || null,symbol,x:event.clientX,y:event.clientY,moved:false,pointer:event.pointerId};
  (square || palette).setPointerCapture(event.pointerId);
}
function dragMove(event) {
  const drag=state.drag;if(!drag)return;
  if(Math.hypot(event.clientX-drag.x,event.clientY-drag.y)>5)drag.moved=true;
  if(!drag.moved)return;
  event.preventDefault();hidden("drag-ghost",false);
  $("drag-ghost").querySelector("img").src=pieceURL(drag.symbol);
  $("drag-ghost").style.left=`${event.clientX-32}px`;$("drag-ghost").style.top=`${event.clientY-32}px`;
}
function dragEnd(event) {
  const drag=state.drag;if(!drag)return;
  state.drag=null;hidden("drag-ghost",true);
  if(!drag.moved)return;
  state.suppressClick=performance.now()+250;
  const square=document.elementFromPoint(event.clientX,event.clientY)?.closest("[data-square]")?.dataset.square;
  if(square===drag.from)return;
  if(state.editing || state.freeMove) {if(square || state.editing)editPiece(drag.from,square,drag.symbol);}
  else if(square && drag.from) attemptMove(drag.from,square);
}
function selectEngine(engine) {
  if(!["Engine1700","SacrificeMonster"].includes(engine))engine="SacrificeMonster";
  if(state.engine!==engine)cancelAnalysis();state.engine=engine;
  for(const button of document.querySelectorAll("[data-engine]")) {const active=button.dataset.engine===engine;button.classList.toggle("active",active);button.setAttribute("aria-pressed",String(active));}
  hidden("aggression-setting",engine!=="SacrificeMonster");hidden("elo-setting",engine!=="Engine1700");
  updateThreadSummary();remember();
}
function updateThreadSummary() {
  if(!state.config)return;
  const count=$("threads").value==="auto"?(state.engine==="Engine1700"?1:state.config.hardware.defaults.Threads):Number($("threads").value);
  $("thread-summary").textContent=`${count} ${count===1?"thread":"threads"} · ${$("hash").selectedOptions[0].textContent==="Automatic"?"automatic hash":$("hash").selectedOptions[0].textContent+" hash"}`;
}
function humanNodes(nodes) {return nodes>=1e9?(nodes/1e9).toFixed(2)+" B":nodes>=1e6?(nodes/1e6).toFixed(2)+" M":nodes>=1000?Math.round(nodes/1000)+" K":String(nodes||"—");}
function renderResult(result) {
  hidden("result-empty",!!result);hidden("result-body",!result);
  $("result-state").classList.toggle("thinking",state.running);
  if(!result) {$("result-state").textContent="READY";showEval();$("quick-best").textContent="—";$("quick-score").textContent="";$("quick-play").disabled=true;renderArrow();return;}
  $("result-state").textContent=result.state==="completed"?"COMPLETE":result.state==="cancelled"?"STOPPED":result.state==="pending"?"STARTING":"SEARCHING";
  const first=result.pv?.[0];
  $("best-san").textContent=result.best_san || first?.san || "…";
  const move=result.best_move || first?.uci;
  $("best-coordinates").textContent=move?`${move.slice(0,2)} → ${move.slice(2,4)}${move.length>4?" = "+move[4].toUpperCase():""}`:"Looking for the idea…";
  const sign=state.position.turn==="w"?1:-1;
  let whitePercent=null;
  if(result.mate!==null && result.mate!==undefined) {
    const whiteMate=result.mate*sign;
    $("score").textContent=`${whiteMate<0?"−":""}#${Math.abs(result.mate)}`;whitePercent=whiteMate>0?100:0;
  } else if(result.cp!==null && result.cp!==undefined) {
    const score=result.cp*sign/100;$("score").textContent=(score>=0?"+":"−")+Math.abs(score).toFixed(2);
    whitePercent=50+50*Math.tanh(result.cp*sign/400);
  } else $("score").textContent="—";
  $("depth").textContent=result.depth || "—";$("nodes").textContent=humanNodes(result.nodes);$("elapsed").textContent=`${Number(result.elapsed||0).toFixed(1)}s`;
  renderTopLines(result);
  $("variation").innerHTML=(result.pv||[]).map((p,i)=>`<span class="pv-move ${i===0?"first-ply":""}">${p.color==="w"||i===0?`<span class="ply-number">${p.number}${p.color==="w"?".":"…"}</span>`:""}${escapeHTML(p.san)}</span>`).join("") || '<span class="setting-note">Waiting for a principal variation…</span>';
  hidden("sacrifice-tag",!result.investment || result.investment.net<70);
  if(result.investment?.net>=70)$("sacrifice-tag").textContent=`${result.investment.queen?"Queen sacrifice":result.investment.pieces>1?"Multi-piece combination":"Material investment"} · ${(result.investment.net/100).toFixed(1)} pawns in the line`;
  hidden("wdl",!result.wdl);
  if(result.wdl) {
    const wdl=sign===1?result.wdl:[...result.wdl].reverse();
    ["wdl-white","wdl-draw","wdl-black"].forEach((id,i)=>$(id).style.width=`${wdl[i]/10}%`);
    $("wdl").title=`Estimated self-play outcomes: White ${wdl[0]/10}% · Draw ${wdl[1]/10}% · Black ${wdl[2]/10}%`;
    whitePercent=(wdl[0]+wdl[1]/2)/10;
  }
  if(whitePercent===null)showEval();
  else {$("eval-white").style.height=`${whitePercent}%`;$("eval-badge").textContent=evalLabel($("score").textContent,whitePercent);}
  $("play-best").disabled=state.running || !result.best_move || !state.position.legal_moves.some(m=>m.uci===result.best_move);
  $("play-best").querySelector("span").textContent=result.best_san?`Play ${result.best_san}`:"Play this move";
  $("quick-best").textContent=$("best-san").textContent;$("quick-score").textContent=$("score").textContent;$("quick-play").disabled=$("play-best").disabled;
  renderArrow();
}
async function calculate() {
  if(state.running || !state.position?.valid || state.position.game_over || state.positionBusy)return;
  cancelAnalysis();const generation=state.analysisGeneration;
  state.running=true;state.selected=null;renderBoard();
  state.result={state:"pending",pv:[],cp:null,mate:null,depth:0,nodes:0,elapsed:0};
  renderResult(state.result);hidden("calculate",true);hidden("stop",false);hidden("search-progress",false);$("progress-fill").style.width="0%";updateCalculate();
  const seconds=Number($("think-time").value);
  try {
    const job=await api("/api/analyze",{root_fen:state.rootFen,moves:state.history.slice(0,state.ply),engine:state.engine,
      seconds,aggression:Number($("aggression").value),elo:Number($("elo").value),threads:$("threads").value,hash:$("hash").value});
    if(generation!==state.analysisGeneration){api(`/api/analysis/${job.id}/stop`,{}).catch(()=>{});return;}
    state.job=job.id;
    async function poll() {
      try {
        const result=await api(`/api/analysis/${job.id}`);
        if(generation!==state.analysisGeneration)return;
        if(result.state==="error")throw new Error(result.error);
        state.result=result;
        const done=["completed","cancelled"].includes(result.state);
        state.running=!done;
        $("thinking-time").textContent=$("quick-time").textContent=`${result.elapsed.toFixed(1)}s`;
        $("progress-fill").style.width=`${done?100:Math.min(94,100*result.elapsed/seconds)}%`;
        renderResult(result);
        if(done){archiveIdea(result);if(result.cp===null&&result.mate===null&&!result.wdl)showEval();state.job=null;hidden("stop",true);hidden("calculate",false);hidden("search-progress",true);updateCalculate();}
        else state.pollTimer=setTimeout(poll,220);
      } catch(error) {if(generation!==state.analysisGeneration)return;cancelAnalysis();toast(error.message,true);}
    }
    await poll();remember();
  } catch(error) {if(generation===state.analysisGeneration){cancelAnalysis();toast(error.message,true);}}
}
async function stop() {
  if(!state.job) {cancelAnalysis();return;}
  $("stop").disabled=true;
  try {await api(`/api/analysis/${state.job}/stop`,{});}catch(error){toast(error.message,true);cancelAnalysis();}
  finally {$("stop").disabled=false;}
}
function changeDetails() {
  if(!state.position)return;
  const parts=state.position.fen.split(" ");parts[1]=document.querySelector('input[name="turn"]:checked').value;
  parts[2]=[...document.querySelectorAll("[data-castle]:checked")].map(e=>e.dataset.castle).join("") || "-";parts[3]="-";
  loadPosition(parts.join(" "));
}
async function copyText(text, input) {
  try {await navigator.clipboard.writeText(text);toast("Copied to clipboard.");}
  catch {input?.select();toast("Select and copy the text with Ctrl+C.");}
}
function renderSaved() {
  $("saved-count").textContent=state.saved.length;
  $("saved-panel").innerHTML=state.saved.length?state.saved.map((p,i)=>`<div class="saved-item"><button data-saved="${i}"><strong>${escapeHTML(p.name)}</strong><small>${p.moves?.length || 0} moves · saved on this computer</small></button><button class="remove-saved" data-remove="${i}" aria-label="Remove saved position ${escapeHTML(p.name)}">Remove</button></div>`).join(""):'<p class="empty-history">Save a position from the board to return to it later.</p>';
}
function saveLibrary() {try{localStorage.setItem("chesslab.saved.v1",JSON.stringify(state.saved));}catch{toast("This browser could not save the position.",true);}renderSaved();}
function showTab(tab) {
  if(tab===true)tab="saved";if(tab===false)tab="history";
  state.tab=tab;state.savingTab=tab==="saved";
  for(const name of ["history","saved","ideas"]) {const on=name===tab;$(`${name}-tab`).classList.toggle("active",on);$(`${name}-tab`).setAttribute("aria-selected",String(on));hidden(`${name}-panel`,!on);}
}

/* ---- Engine ideas: keep the engine's line after the position changes ---- */
function placementOf(fen) { return String(fen||"").split(" ")[0]; }
function currentPlacement() { return placementOf(state.position?.fen); }
function piecesFromPlacement(placement) {
  const pieces={};const rows=placement.split("/");
  rows.forEach((row,r)=>{let c=0;for(const ch of row){if(/\d/.test(ch))c+=Number(ch);else{pieces[files[c]+(8-r)]=ch;c++;}}});
  return pieces;
}
function placementFromPieces(pieces) {
  const rows=[];
  for(let rank=8;rank>=1;rank--){let row="",empty=0;for(const file of files){const piece=pieces[file+rank];if(piece){if(empty)row+=empty;empty=0;row+=piece;}else empty++;}if(empty)row+=empty;rows.push(row);}
  return rows.join("/");
}
function applyUci(pieces,uci) {
  const next={...pieces},from=uci.slice(0,2),to=uci.slice(2,4),piece=next[from];
  if(!piece)return next;
  const white=piece===piece.toUpperCase(),kind=piece.toLowerCase();
  if(kind==="k"&&Math.abs(files.indexOf(from[0])-files.indexOf(to[0]))===2) {
    const rank=from[1],kingSide=to[0]==="g";
    const rookFrom=(kingSide?"h":"a")+rank,rookTo=(kingSide?"f":"d")+rank;
    next[rookTo]=next[rookFrom];delete next[rookFrom];
  }
  if(kind==="p"&&from[0]!==to[0]&&!next[to])delete next[to[0]+from[1]];
  delete next[from];
  next[to]=uci.length>4?(white?uci[4].toUpperCase():uci[4].toLowerCase()):piece;
  return next;
}
function scoreText(result) {
  const sign=String(result.fen||"").split(" ")[1]==="b"?-1:1;
  if(result.mate!==null&&result.mate!==undefined){const m=result.mate*sign;return `${m<0?"−":""}#${Math.abs(result.mate)}`;}
  if(result.cp!==null&&result.cp!==undefined){const v=result.cp*sign/100;return (v>=0?"+":"−")+Math.abs(v).toFixed(2);}
  return "";
}
function archiveIdea(result) {
  if(!result||result.archived||!result.fen||!result.pv?.length)return;
  result.archived=true;
  const tops=topLines(result);
  const main=tops[0]?.pv?.length>result.pv.length?tops[0].pv:result.pv;
  const pv=main.map(p=>({uci:p.uci,san:p.san,number:p.number,color:p.color}));
  const alts=tops.slice(1).map(l=>({score:l.score||"",pv:l.pv.slice(0,6).map(p=>({uci:p.uci,san:p.san,number:p.number,color:p.color}))}));
  let pieces=piecesFromPlacement(placementOf(result.fen));const placements=[placementOf(result.fen)];
  for(const move of pv){pieces=applyUci(pieces,move.uci);placements.push(placementFromPieces(pieces));}
  const idea={fen:result.fen,pv,alts,placements,score:scoreText(result),depth:result.depth||0,engine:state.engine,time:Date.now()};
  const same=state.ideas.findIndex(i=>i.fen===idea.fen&&i.engine===idea.engine);
  if(same>=0)state.ideas.splice(same,1);
  state.ideas.unshift(idea);state.ideas=state.ideas.slice(0,40);state.ideaHidden=false;
  saveIdeas();renderIdea();
}
function saveIdeas() {try{localStorage.setItem("chesslab.ideas.v1",JSON.stringify(state.ideas));}catch{/* storage unavailable */}renderIdeasPanel();}
function ideaProgress(idea) {
  const here=currentPlacement();
  for(let i=idea.placements.length-1;i>=0;i--)if(idea.placements[i]===here)return i;
  return -1;
}
function activeIdea() {
  // Prefer the newest idea the board is still following; otherwise the newest idea.
  for(const idea of state.ideas)if(ideaProgress(idea)>=0)return idea;
  return state.ideas[0]||null;
}
function ideaMovesHTML(idea,played,clickable,limit=Infinity) {
  const shown=Math.min(idea.pv.length,Math.max(0,played)+limit);
  return idea.pv.slice(0,shown).map((p,i)=>{
    const cls=i<played?"played":i===played?"next":"";
    const number=p.color==="w"||i===0?`<span class="ply-number">${p.number}${p.color==="w"?".":"…"}</span>`:"";
    const legal=clickable&&i===played&&state.position?.legal_moves?.some(m=>m.uci===p.uci);
    return legal?`<button class="idea-move ${cls}" data-idea-uci="${escapeHTML(p.uci)}" title="Play ${escapeHTML(p.san)}">${number}${escapeHTML(p.san)}</button>`
               :`<span class="idea-move ${cls}">${number}${escapeHTML(p.san)}</span>`;
  }).join(" ")+(shown<idea.pv.length?` <span class="idea-move more">+${idea.pv.length-shown}</span>`:"");
}
function renderIdea() {
  const idea=activeIdea();
  hidden("idea-strip",!idea||state.ideaHidden);
  renderIdeasPanel();
  if(!idea||state.ideaHidden)return;
  const progress=ideaProgress(idea),following=progress>=0,done=following&&progress>=idea.pv.length;
  $("idea-strip").classList.toggle("off-line",!following);
  $("idea-status").textContent=!following?"you left this line":done?"line finished":progress===0?"from this position":`${progress}/${idea.pv.length} played · next ${idea.pv[progress].san}`;
  $("idea-line").innerHTML=ideaMovesHTML(idea,following?progress:-1,following,10);
  const atStart=following&&progress===0;
  $("idea-alts").innerHTML=(idea.alts||[]).map((a,i)=>{
    const legal=atStart&&state.position?.legal_moves?.some(m=>m.uci===a.pv[0]?.uci);
    const first=legal?`<button class="idea-move alt-first" data-idea-uci="${escapeHTML(a.pv[0].uci)}">${escapeHTML(a.pv[0].san)}</button>`:`<strong>${escapeHTML(a.pv[0]?.san||"")}</strong>`;
    return `<div class="idea-alt"><span class="line-rank">${i+2}</span>${first}<span class="alt-rest">${shortLine(a.pv.slice(1),3)}</span><span class="line-score">${escapeHTML(a.score)}</span></div>`;
  }).join("");
  $("idea-meta").textContent=`${idea.engine}${idea.score?` · ${idea.score}`:""}${idea.depth?` · depth ${idea.depth}`:""}${following&&!done?" · tap the gold move to play it":""}`;
}
function renderIdeasPanel() {
  $("ideas-count").textContent=state.ideas.length;
  $("ideas-panel").innerHTML=state.ideas.length
    ?state.ideas.map((idea,i)=>`<div class="saved-item idea-item"><button data-idea="${i}"><span class="idea-line small">${ideaMovesHTML(idea,-1,false)}</span><small>${escapeHTML(idea.engine)}${idea.alts?.length?` · also ${idea.alts.map(a=>escapeHTML(a.pv[0]?.san||"")).join(", ")}`:""}${idea.score?` · ${idea.score}`:""}${idea.depth?` · depth ${idea.depth}`:""} · ${new Date(idea.time).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})}</small></button><button class="remove-saved" data-remove-idea="${i}" aria-label="Remove idea">Remove</button></div>`).join("")+'<button id="clear-ideas" class="text-button clear-ideas">Clear all ideas</button>'
    :'<p class="empty-history">Every line the engine calculates is kept here, even after you play on. Tap one to go back to its position.</p><button id="clear-ideas" class="text-button clear-ideas" hidden></button>';
}
function mirrorButton(sourceId,targetId) {
  const source=$(sourceId),target=$(targetId);
  const sync=()=>{target.disabled=source.disabled;target.toggleAttribute("hidden",source.hidden);};
  new MutationObserver(sync).observe(source,{attributes:true,attributeFilter:["hidden","disabled"]});sync();
}
function renderThemeToggle() {
  const dark=document.documentElement.dataset.theme==="dark";
  $("theme-toggle").textContent=dark?"Light":"Dark";
  $("theme-toggle").setAttribute("aria-label",`Switch to ${dark?"light":"dark"} theme`);
  document.querySelector('meta[name="theme-color"]').content=dark?"#101412":"#f5f6f1";
}
/* ---- Always-on evaluation bar ---- */
function evalLabel(score,percent) {
  const lead=percent>=50?"White":"Black",gap=Math.abs(percent-50);
  if(score.includes("#"))return `${score} · ${lead} mates`;
  if(gap<4)return `${score} · Equal`;
  return `${score} · ${lead} ${gap<15?"slightly better":gap<30?"better":"winning"}`;
}
function showEval() {
  $("eval-white").style.height=`${state.evalScore.percent}%`;
  $("eval-badge").textContent=state.evalScore.text;
  $("eval-badge").classList.toggle("black-ahead",state.evalScore.percent<46);
  $("eval-badge").classList.toggle("white-ahead",state.evalScore.percent>54);
}
function setEval(percent,text,fen) {
  state.evalScore={percent,text,fen};
  // A finished calculation keeps the bar until the board changes.
  if(!state.running&&!(state.result&&state.result.fen===state.position?.fen&&state.result.state!=="pending"))showEval();
}
function requestEval() {
  clearTimeout(state.evalTimer);
  const position=state.position;
  if(!position)return;
  if(!position.valid){setEval(50,"—",position.fen);return;}
  if(position.game_over) {
    const mated=position.check&&!position.legal_moves.length;
    if(mated){const whiteWon=position.turn==="b";setEval(whiteWon?100:0,`${whiteWon?"1-0":"0-1"} · Checkmate`,position.fen);}
    else setEval(50,"½-½ · Draw",position.fen);
    return;
  }
  if(state.evalScore.fen===position.fen){showEval();return;}
  const fen=position.fen;
  state.evalTimer=setTimeout(async()=>{
    if(state.running)return;
    try {
      const value=await api("/api/eval",{root_fen:state.rootFen,moves:state.history.slice(0,state.ply)});
      if(value.stale||value.fen!==state.position?.fen||fen!==value.fen)return;
      const sign=fen.split(" ")[1]==="b"?-1:1;let percent=50,score="0.00";
      if(value.mate!==null&&value.mate!==undefined){const m=value.mate*sign;percent=m>0?100:0;score=`${m<0?"−":"+"}#${Math.abs(value.mate)}`;}
      else if(value.cp!==null&&value.cp!==undefined){const v=value.cp*sign;percent=50+50*Math.tanh(v/400);score=(v>=0?"+":"−")+Math.abs(v/100).toFixed(2);}
      if(value.wdl&&value.mate===null){const wdl=sign===1?value.wdl:[...value.wdl].reverse();percent=(wdl[0]+wdl[1]/2)/10;}
      setEval(percent,evalLabel(score,percent),fen);
    } catch { /* the bar simply keeps its last value */ }
  },150);
}
function bindEvents() {
  $("board").addEventListener("click",event=>{if(performance.now()<state.suppressClick)return;const square=event.target.closest("[data-square]");if(square)onSquare(square.dataset.square);});
  for(const id of ["board","palette"]) {
    $(id).addEventListener("pointerdown",dragStart);$(id).addEventListener("pointermove",dragMove);$(id).addEventListener("pointerup",dragEnd);
    $(id).addEventListener("pointercancel",()=>{state.drag=null;hidden("drag-ghost",true);});
  }
  $("board").addEventListener("keydown",event=>{
    const square=event.target.closest("[data-square]");if(!square)return;
    const directions={ArrowLeft:[0,-1],ArrowRight:[0,1],ArrowUp:[-1,0],ArrowDown:[1,0]};
    if(directions[event.key]) {event.preventDefault();const centers=centerOf(square.dataset.square);const row=Math.floor(centers[1]/100),col=Math.floor(centers[0]/100),[dr,dc]=directions[event.key];focusSquare(squareAt(Math.min(7,Math.max(0,row+dr)),Math.min(7,Math.max(0,col+dc))));}
  });
  $("play-mode").onclick=()=>setBoardMode("play");$("free-mode").onclick=()=>setBoardMode("free");$("edit-mode").onclick=()=>setBoardMode("setup");
  $("undo-edit").onclick=undoEdit;
  $("palette").onclick=event=>{if(performance.now()<state.suppressClick)return;const button=event.target.closest("[data-piece]");if(button){cancelAnalysis();state.editing=true;state.freeMove=false;state.brush=state.brush===button.dataset.piece?null:button.dataset.piece;state.selected=null;renderMode();renderBoard();remember();}};
  $("erase").onclick=()=>{cancelAnalysis();state.editing=true;state.freeMove=false;state.brush=state.brush==="erase"?null:"erase";state.selected=null;renderMode();renderBoard();remember();};
  $("move-tool").onclick=()=>{state.brush=null;state.selected=null;renderMode();renderBoard();};
  $("clear-board").onclick=()=>{state.selected=null;loadPosition("8/8/8/8/8/8/8/8 w - - 0 1");};
  $("reset").onclick=()=>{state.editing=false;state.brush=null;loadPosition(state.config.start_fen);};
  $("flip").onclick=()=>{state.flipped=!state.flipped;renderBoard();remember();};
  const navigate=ply=>loadPosition(state.rootFen,state.history.slice(0,Math.max(0,Math.min(ply,state.history.length))),true);
  $("first").onclick=()=>navigate(0);$("previous").onclick=()=>navigate(state.ply-1);$("next").onclick=()=>navigate(state.ply+1);$("last").onclick=()=>navigate(state.history.length);
  $("history-panel").onclick=event=>{const button=event.target.closest("[data-ply]");if(button)navigate(Number(button.dataset.ply));};
  $("fen-load").onclick=()=>loadPosition($("fen").value.trim());$("fen").onkeydown=event=>{if(event.key==="Enter"){event.preventDefault();$("fen-load").click();}};
  $("fen-copy").onclick=()=>copyText($("fen").value,$("fen"));
  document.querySelectorAll("[data-engine]").forEach(button=>button.onclick=()=>selectEngine(button.dataset.engine));
  $("aggression").oninput=()=>{$("aggression-value").textContent=$("aggression").value;cancelAnalysis();remember();};
  for(const id of ["think-time","threads","hash","elo"])$(id).onchange=()=>{cancelAnalysis();updateThreadSummary();remember();};
  $("top-lines").onclick=event=>{const row=event.target.closest("[data-line-uci]");if(row)playUci(row.dataset.lineUci);};
  $("calculate").onclick=calculate;$("stop").onclick=stop;$("play-best").onclick=()=>{if(state.result?.best_move)playUci(state.result.best_move);};
  $("promotion-pieces").onclick=event=>{
    const edit=event.target.closest("[data-edit-promotion]");
    if(edit && state.pendingEdit){const {from,to}=state.pendingEdit;state.pendingEdit=null;$("promotion-dialog").close();editPiece(from,to,edit.dataset.editPromotion);return;}
    const button=event.target.closest("[data-promotion]");if(button)playUci(button.dataset.promotion);
  };
  document.querySelectorAll('input[name="turn"], [data-castle]').forEach(input=>input.onchange=changeDetails);
  document.querySelectorAll(".close-dialog").forEach(button=>button.onclick=()=>button.closest("dialog").close());
  document.querySelectorAll("dialog").forEach(dialog=>dialog.addEventListener("click",event=>{if(event.target===dialog){const r=dialog.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)dialog.close();}}));
  $("help").onclick=()=>$("help-dialog").showModal();
  $("pgn-open").onclick=()=>{$("pgn-text").value=state.position?.pgn || "";$("pgn-dialog").showModal();};
  $("pgn-copy").onclick=()=>copyText($("pgn-text").value,$("pgn-text"));
  $("pgn-import").onclick=async()=>{try{const p=await api("/api/pgn",{pgn:$("pgn-text").value});$("pgn-dialog").close();state.editing=false;await loadPosition(p.root_fen,p.moves);toast("Game imported. Use the arrows to explore it.");}catch(error){toast(error.message,true);}};
  $("save-open").onclick=()=>{$("position-name").value="";$("save-dialog").showModal();};
  $("save-position").onclick=()=>{state.saved.unshift({name:$("position-name").value.trim().slice(0,80)||`Position ${state.saved.length+1}`,root_fen:state.rootFen,moves:state.history.slice(0,state.ply)});state.saved=state.saved.slice(0,30);saveLibrary();$("save-dialog").close();showTab(true);toast("Position saved on this computer.");};
  $("position-name").onkeydown=event=>{if(event.key==="Enter"){event.preventDefault();$("save-position").click();}};
  $("history-tab").onclick=()=>showTab("history");$("saved-tab").onclick=()=>showTab("saved");$("ideas-tab").onclick=()=>showTab("ideas");
  $("quick-calc").onclick=calculate;$("quick-stop").onclick=stop;$("quick-play").onclick=()=>$("play-best").click();
  mirrorButton("calculate","quick-calc");mirrorButton("stop","quick-stop");
  $("idea-dismiss").onclick=()=>{state.ideaHidden=true;renderIdea();};
  $("idea-line").onclick=$("idea-alts").onclick=event=>{const move=event.target.closest("[data-idea-uci]");if(move&&state.position?.legal_moves.some(m=>m.uci===move.dataset.ideaUci))playUci(move.dataset.ideaUci);};
  $("ideas-panel").onclick=event=>{
    if(event.target.closest("#clear-ideas")){state.ideas=[];saveIdeas();renderIdea();return;}
    const load=event.target.closest("[data-idea]"),remove=event.target.closest("[data-remove-idea]");
    if(remove){state.ideas.splice(Number(remove.dataset.removeIdea),1);saveIdeas();renderIdea();return;}
    if(load){const idea=state.ideas[Number(load.dataset.idea)];state.ideas.splice(Number(load.dataset.idea),1);state.ideas.unshift(idea);state.ideaHidden=false;saveIdeas();
      if(currentPlacement()===idea.placements[0])renderIdea();else{state.editing=false;loadPosition(idea.fen);}showTab("history");}
  };
  $("theme-toggle").onclick=()=>{const theme=document.documentElement.dataset.theme==="dark"?"light":"dark";document.documentElement.dataset.theme=theme;try{localStorage.setItem("chesslab.theme.v1",theme);}catch{}renderThemeToggle();};
  renderThemeToggle();
  $("saved-panel").onclick=event=>{const load=event.target.closest("[data-saved]"),remove=event.target.closest("[data-remove]");if(load){const p=state.saved[Number(load.dataset.saved)];loadPosition(p.root_fen,p.moves);showTab(false);toast(p.name);}else if(remove){state.saved.splice(Number(remove.dataset.remove),1);saveLibrary();}};
  $("examples").onclick=event=>{const button=event.target.closest("[data-example]");if(button){const p=state.config.examples[Number(button.dataset.example)];state.editing=false;loadPosition(p.fen);toast(`${p.name} · ${p.description}`);}};
  $("close-app").onclick=async()=>{try{cancelAnalysis();await api("/api/shutdown",{});$("position-label").textContent="Chess Lab is closed. You can close this tab.";$("calculate").disabled=true;toast("Chess Lab is closed. Open the launcher to return.");}catch(error){toast(error.message,true);}};
  document.addEventListener("keydown",event=>{
    if(event.defaultPrevented || document.querySelector("dialog[open]"))return;
    if(event.key==="Escape" && state.selected){state.selected=null;renderBoard();return;}
    if(event.key==="Enter" && !["INPUT","TEXTAREA","SELECT","BUTTON"].includes(event.target.tagName)){event.preventDefault();calculate();}
  });
}
async function initialize() {
  bindEvents();
  try {
    state.config=await api("/api/config");
    if(state.config.embedded)hidden("close-app",true);
    api("/api/update").then(update=>{
      if(!update.available)return;
      $("update-banner").innerHTML=`Chess Lab ${update.latest} is out (you have ${update.current}). <a href="${escapeHTML(update.url)}" target="_blank" rel="noopener">Download it</a>, close this app, and replace the ChessLab folder. <button class="text-button" id="update-dismiss">Later</button>`;
      hidden("update-banner",false);$("update-dismiss").onclick=()=>hidden("update-banner",true);
    }).catch(()=>{});
    for(let n=1;n<=state.config.hardware.logical;n++)$("threads").add(new Option(String(n),String(n)));
    const maxHash=Math.min(8192,Math.floor(state.config.hardware.ram_gb*1024/3));
    for(const option of [...$("hash").options])if(option.value!=="auto"&&Number(option.value)>maxHash)option.remove();
    $("hardware-note").textContent=`${state.config.hardware.name} · ${state.config.hardware.ram_gb} GB RAM. Automatic instruction selection.`;
    const symbols=["K","Q","R","B","N","P","k","q","r","b","n","p"];
    $("white-palette").innerHTML=symbols.slice(0,6).map(p=>`<button class="palette-piece" data-piece="${p}" aria-label="Place ${pieceDescription(p)}"><img src="${pieceURL(p)}" alt=""></button>`).join("");
    $("black-palette").innerHTML=symbols.slice(6).map(p=>`<button class="palette-piece" data-piece="${p}" aria-label="Place ${pieceDescription(p)}"><img src="${pieceURL(p)}" alt=""></button>`).join("");
    $("examples").innerHTML=state.config.examples.map((p,i)=>`<button class="example-button" data-example="${i}"><img src="${pieceURL(i===0?"Q":i===1?"R":"r")}" alt=""><span><strong>${escapeHTML(p.name)}</strong><small>${escapeHTML(p.description)}</small></span><svg><use href="#i-arrow"/></svg></button>`).join("");
    let cached=null;try{cached=JSON.parse(localStorage.getItem("chesslab.session.v1"));state.saved=JSON.parse(localStorage.getItem("chesslab.saved.v1")||"[]");if(!Array.isArray(state.saved))state.saved=[];}catch{state.saved=[];}
    renderSaved();
    try{const ideas=JSON.parse(localStorage.getItem("chesslab.ideas.v1")||"[]");if(Array.isArray(ideas))state.ideas=ideas.filter(i=>i&&Array.isArray(i.pv)&&Array.isArray(i.placements));}catch{state.ideas=[];}
    renderIdeasPanel();
    if(cached) {
      state.flipped=!!cached.flipped;
      state.editing=cached.mode==="setup";state.freeMove=cached.mode!=="play"&&cached.mode!=="setup";
      for(const [id,key] of [["think-time","seconds"],["aggression","aggression"],["elo","elo"],["threads","threads"],["hash","hash"]]) {
        if(cached[key]!==undefined){const element=$(id);element.value=String(cached[key]);if(element.tagName==="SELECT"&&!element.value)element.value=id==="think-time"?"3":"auto";}
      }
      $("aggression-value").textContent=$("aggression").value;
      state.history=Array.isArray(cached.moves)?cached.moves:[];
      await loadPosition(cached.root_fen||state.config.start_fen,state.history);
      if(state.position && cached.ply>=0 && cached.ply<state.history.length)await loadPosition(state.rootFen,state.history.slice(0,cached.ply),true);
    }
    if(!state.position)await loadPosition(state.config.start_fen);
    selectEngine(cached?.engine || "SacrificeMonster");updateThreadSummary();
  } catch(error) {toast(error.message,true);$("position-label").textContent="Open Chess Lab to connect to your engines.";}
}
initialize();
