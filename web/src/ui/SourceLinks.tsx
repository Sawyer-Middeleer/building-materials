import { sourcePdfUrl, type GraphNode } from "../api/client";

export interface CitedSourceEntry {
  source: GraphNode;
  page?: string | number;
}

interface SourceLinksProps {
  sources: CitedSourceEntry[];
}

export function SourceLinks({ sources }: SourceLinksProps) {
  if (sources.length === 0) return null;

  return (
    <div className="sources-row">
      {sources.map(({ source, page }) => {
        const href = sourcePdfUrl(source, page);
        const label = `${source.label}${page ? ` · p. ${page}` : ""} ↗`;
        return href ? (
          <a
            key={source.id}
            className="source-link"
            href={href}
            target="_blank"
            rel="noreferrer"
          >
            {label}
          </a>
        ) : (
          <span key={source.id} className="source-link">
            {source.label}
          </span>
        );
      })}
    </div>
  );
}
