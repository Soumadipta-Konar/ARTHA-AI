
import { useEffect, useState } from 'react';
import { apiClient } from '../../api/client';
import './business.css';

type Retailer = {code:string;name:string};
type Invoice = {invoice:string;due:string;amount_paise:number;paid_paise:number;open_paise:number;on_time:boolean;payments:{id:string;date:string;amount_paise:number}[]};
type Summary = {on_time:number;settled:number;open_paise:number;overdue_paise:number;available_credit_paise?:number;evidence?:Invoice[];issues:string[]};
type Result = {status:string;policy_version:string;total_paise:number;unit_paise:number;reasons:string[];checks:Record<string,boolean>;alternative_days:number|null;existing_overdue_paise:number;notice:string};
const money=(n:number)=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'}).format(n/100);

export function BusinessPage(){
 const [retailers,setRetailers]=useState<Retailer[]>([]),[selected,setSelected]=useState('repeat'),[query,setQuery]=useState('');
 const [summary,setSummary]=useState<Summary|null>(null),[results,setResults]=useState<Result[]>([]);
 const [amount,setAmount]=useState('1000'),[quantity,setQuantity]=useState('2'),[basis,setBasis]=useState('unit'),[days,setDays]=useState(30);
 const [error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{apiClient.get<Retailer[]>('/business/retailers').then(r=>setRetailers(r.data)).catch(()=>setError('Business membership is required. Sign in with the disposable company account.'));},[]);
 useEffect(()=>{
  let active=true;setBusy(true);setError('');setResults([]);setSummary(null);
  const n=Number(amount),q=Number(quantity);
  if(!/^[0-9]+([.][0-9]{1,2})?$/.test(amount)||!Number.isInteger(q)||q<1||n<=0){setBusy(false);setError('Enter a positive amount with at most two decimal places and a whole quantity.');return;}
  const request={retailer:selected,product:'demo-widget',amount_paise:Math.round(n*100),quantity:q,basis};
  Promise.all([apiClient.get<Summary>('/business/retailers/'+encodeURIComponent(selected)),...([30,0].map(d=>apiClient.post<Result>('/business/preview',{...request,days:d})))])
   .then(([s,...r])=>{if(active){setSummary(s.data as Summary);setResults(r.map(x=>x.data as Result));}})
   .catch(()=>{if(active)setError('Preview unavailable. Check membership and quote inputs.');})
   .finally(()=>{if(active)setBusy(false);});
  return ()=>{active=false;};
 },[selected,amount,quantity,basis]);
 const current=results[days===30?0:1];
 return <main className="business-demo">
  <header><p className="business-label">ARTHA AI for Business ? Synthetic local preview</p><h1>Commercial policy checks</h1><p>Company A ? Evidence as of 20 December 2026. No orders or credit are issued.</p></header>
  <div className="business-layout"><aside><label>Find retailer<input value={query} onChange={e=>setQuery(e.target.value)} /></label>
  {retailers.filter(r=>r.name.toLowerCase().includes(query.toLowerCase())).map(r=><button key={r.code} aria-pressed={selected===r.code} onClick={()=>setSelected(r.code)}>{r.name}</button>)}</aside>
  <section><div className="business-panel"><h2>Quote simulator</h2><div className="business-inputs">
  <label>Price in INR<input inputMode="decimal" value={amount} onChange={e=>setAmount(e.target.value)}/></label>
  <label>Quantity<input type="number" min="1" value={quantity} onChange={e=>setQuantity(e.target.value)}/></label>
  <label>Price basis<select value={basis} onChange={e=>setBasis(e.target.value)}><option value="unit">Per unit</option><option value="total">Entire order</option><option value="ambiguous">Not confirmed</option></select></label></div>
  <div className="business-terms"><button aria-pressed={days===30} onClick={()=>setDays(30)}>Net 30</button><button aria-pressed={days===0} onClick={()=>setDays(0)}>Pay today</button></div>
  {busy&&<p role="status">Calculating preview?</p>}{error&&<p role="alert">{error}</p>}
  {current&&<><h2>{current.status.toUpperCase()}</h2><p>{money(current.total_paise)} total ? {money(current.unit_paise)} per unit ? Policy {current.policy_version}</p><p>{current.notice}</p></>}</div>
  {summary&&<div className="business-panel"><h2>Retailer evidence</h2><div className="business-metrics"><p>On time <strong>{summary.on_time}/{summary.settled} settled invoices</strong></p><p>Open balance <strong>{money(summary.open_paise)}</strong></p><p>Overdue <strong>{money(summary.overdue_paise)}</strong></p><p>Available credit <strong>{summary.available_credit_paise===undefined?'Restricted':money(summary.available_credit_paise)}</strong></p></div>
  {summary.issues.map(x=><p key={x}>{x}</p>)}
  <details><summary>Invoice timeline ? Why this evidence?</summary>{summary.evidence?.map(i=><article key={i.invoice}><strong>{i.invoice}</strong><p>Due {i.due} ? Invoice {money(i.amount_paise)} ? Paid {money(i.paid_paise)} ? Open {money(i.open_paise)}</p>{i.payments.map(p=><p key={p.id}>Payment {p.id} ? {p.date} ? {money(p.amount_paise)}</p>)}</article>)}</details></div>}
  {current&&<div className="business-panel"><h2>Why this decision?</h2>{current.reasons.length?current.reasons.map(r=><p key={r}>{r}</p>):<p>All commercial policy checks pass.</p>}
  <table><caption>Only payment timing changes between these previews.</caption><thead><tr><th>Check</th><th>Net 30</th><th>Pay today</th></tr></thead><tbody>{Object.keys(current.checks).map(k=><tr key={k}><th>{k.split('_').join(' ')}</th>{results.map((r,i)=><td key={i}>{r.checks[k]?'Pass':'Requires action'}</td>)}</tr>)}</tbody></table></div>}
  </section></div></main>;
}
