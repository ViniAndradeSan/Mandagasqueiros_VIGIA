import type { ReactNode } from 'react';
import './globals.css';
export const metadata={title:'V.I.G.I.A. | Monitoramento',description:'Monitoramento autorizado de execuções de içamento. Protótipo de apoio à supervisão.'};
export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="pt-BR"><body>{children}</body></html>;
}
