import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

/** Shows text written by an AI employee (Markdown: headings, lists, tables).
 *  Safe by construction: raw HTML in the text is not rendered, and images are dropped, so an
 *  answer can never load anything from another site (a prompt could try to hide data in an image
 *  address). Links open in a new tab without access to this page. */
const COMPONENTS: Components = {
  h1: ({ children }) => <h3 className="mt-4 text-lg font-semibold first:mt-0">{children}</h3>,
  h2: ({ children }) => <h3 className="mt-4 text-base font-semibold first:mt-0">{children}</h3>,
  h3: ({ children }) => <h4 className="mt-3 font-semibold first:mt-0">{children}</h4>,
  h4: ({ children }) => <h4 className="mt-3 font-semibold first:mt-0">{children}</h4>,
  p: ({ children }) => <p className="mt-2 leading-relaxed first:mt-0">{children}</p>,
  ul: ({ children }) => <ul className="mt-2 list-disc ps-5">{children}</ul>,
  ol: ({ children }) => <ol className="mt-2 list-decimal ps-5">{children}</ol>,
  li: ({ children }) => <li className="mt-1">{children}</li>,
  a: ({ children, href }) => (
    <a href={href} target="_blank" rel="noopener noreferrer nofollow" className="text-navy underline">
      {children}
    </a>
  ),
  table: ({ children }) => (
    <div className="relative mt-3 overflow-x-auto rounded-md border border-border">
      <table className="w-full text-sm">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-surface-muted text-text-muted">{children}</thead>,
  th: ({ children }) => <th className="px-3 py-1.5 text-start font-medium">{children}</th>,
  td: ({ children }) => <td className="border-t border-border px-3 py-1.5">{children}</td>,
  code: ({ children }) => <code className="rounded bg-surface-muted px-1 py-0.5 text-[0.9em]">{children}</code>,
  pre: ({ children }) => <pre className="mt-2 overflow-x-auto rounded-md bg-surface-muted p-3 text-sm">{children}</pre>,
  blockquote: ({ children }) => <blockquote className="mt-2 border-s-2 border-border ps-3 text-text-muted">{children}</blockquote>,
  hr: () => <hr className="my-4 border-border" />,
};

export function Markdown({ text }: { text: string }) {
  return (
    <div className="text-sm break-words">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={COMPONENTS} disallowedElements={["img"]} skipHtml>
        {text}
      </ReactMarkdown>
    </div>
  );
}
