import type { MouseEvent, ReactNode } from "react";
import { navigate } from "./router";

interface Props {
  to: string;
  className?: string;
  children: ReactNode;
}

export function Link({ to, className, children }: Readonly<Props>) {
  const follow = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0)
      return;
    event.preventDefault();
    navigate(to);
  };
  return (
    <a href={to} className={className} onClick={follow}>
      {children}
    </a>
  );
}
