import { watchlistFor } from "../procedureWatchlist";
import { iconFor } from "../symptomIcons";

export default function WatchlistTags({ procedure }) {
  return (
    <div className="watchlist">
      <span className="muted small watchlist-label">Watching for:</span>
      <div className="watchlist-tags">
        {watchlistFor(procedure).map((item) => (
          <span key={item} className="tag tag-watch">
            <span aria-hidden="true">{iconFor(item)}</span> {item}
          </span>
        ))}
      </div>
    </div>
  );
}
