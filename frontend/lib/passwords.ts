import { randomBytes, scrypt, timingSafeEqual } from 'node:crypto';

// Fixed work factors; configuration cannot request unbounded work.
const derive=(password:string,salt:Buffer)=>new Promise<Buffer>((resolve,reject)=>
  scrypt(password,salt,32,{N:32768,r:8,p:1,maxmem:64*1024*1024},(e,key)=>e?reject(e):resolve(key)));
export const passwordHashPattern=/^scrypt-v1\$[a-f0-9]{32}\$[a-f0-9]{64}$/;
export async function hashPassword(password:string) {
  if(Buffer.byteLength(password)<16||Buffer.byteLength(password)>256) throw Error('password_length');
  const salt=randomBytes(16);
  return `scrypt-v1$${salt.toString('hex')}$${(await derive(password,salt)).toString('hex')}`;
}
export async function verifyPassword(password:string,encoded:string) {
  if(!passwordHashPattern.test(encoded)||Buffer.byteLength(password)>256) return false;
  const [,salt,key]=encoded.split('$');
  return timingSafeEqual(await derive(password,Buffer.from(salt,'hex')),Buffer.from(key,'hex'));
}
