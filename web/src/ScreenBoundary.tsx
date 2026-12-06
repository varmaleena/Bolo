import { Component, type ReactNode } from "react";

export default class ScreenBoundary extends Component<{children:ReactNode},{failed:boolean}> {
  state = {failed:false};
  static getDerivedStateFromError() { return {failed:true}; }
  componentDidCatch() {
    if (window.parent !== window) window.parent.postMessage({type:'bolo-screen-error'},location.origin);
  }
  render() {
    if (this.state.failed) return <main className="identity-page" role="alert"><h1>This screen could not open.</h1><p>Reload to reconnect to your saved workspace.</p><button className="btn-primary" onClick={()=>location.reload()}>Reload screen</button><a href="/" target="_top">Back to home</a></main>;
    return this.props.children;
  }
}
