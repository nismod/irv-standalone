declare module '*.svg' {
  const url: string;
  export default url;
  export const ReactComponent: React.FunctionComponent<React.SVGProps<SVGSVGElement>>;
}

declare module '*?worker&url' {
  const url: string;
  export default url;
}

declare module '*.css' {}
