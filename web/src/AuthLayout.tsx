import type { ReactNode } from 'react';
import PhoneFrame from './PhoneFrame';

export default function AuthLayout({ children }: { children: ReactNode }) {
  // Demo phones already provide the device frame. The form is shared in both contexts.
  if (window.top !== window) return <div className="auth-phone-body">{children}</div>;
  return <main className="auth-stage"><PhoneFrame><div className="auth-phone-body">{children}</div></PhoneFrame></main>;
}
