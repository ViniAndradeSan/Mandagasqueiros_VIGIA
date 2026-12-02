'use client';
import { useState, type FormEvent } from 'react';
export default function SessionCheck() {
  const [message,setMessage]=useState('Entre com uma conta de demonstração.');
  const [busy,setBusy]=useState(false);
  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();const form=event.currentTarget,data=new FormData(form);setBusy(true);
    try {
      const response=await fetch('/api/auth/login',{method:'POST',credentials:'same-origin',cache:'no-store',
        headers:{'Content-Type':'application/json'},body:JSON.stringify({username:data.get('username'),password:data.get('password')})});
      setMessage(response.ok?'Sessão iniciada.':response.status===429?'Muitas tentativas. Aguarde 15 minutos.':response.status===401?'Usuário ou senha inválidos.':'Login indisponível.');
    }catch {setMessage('Sem comunicação.');}
    finally {form.reset();setBusy(false);}
  }
  return <section aria-labelledby="login-heading"><h2 id="login-heading">Acesso de demonstração</h2>
    <form method="post" action="/api/auth/login" onSubmit={submit}>
      <p><label>Usuário <input name="username" autoComplete="username" required maxLength={64} /></label></p>
      <p><label>Senha <input name="password" type="password" autoComplete="current-password" required maxLength={256} /></label></p>
      <button disabled={busy} type="submit">Entrar</button>
    </form>
    <p><button disabled={busy} onClick={async()=>{
      try {const r=await fetch('/api/auth/session',{cache:'no-store',credentials:'same-origin'});
        if(r.ok){const body=await r.json();setMessage(body.role==='supervisor'?'Sessão de supervisor ativa.':'Sessão de trabalhador ativa.');}
        else setMessage(r.status===401?'Sessão ausente ou expirada.':'Sessão indisponível.');
      }catch {setMessage('Sem comunicação.');}
    }}>Verificar sessão</button>{' '}
    <button disabled={busy} onClick={async()=>{
      try {const r=await fetch('/api/auth/logout',{method:'POST',credentials:'same-origin',cache:'no-store'});
        setMessage(r.ok?'Sessão encerrada.':'Não foi possível encerrar a sessão. Tente novamente.');
      }catch {setMessage('Sem comunicação.');}
    }}>Sair</button></p><p role="status">{message}</p>
  </section>;
}
