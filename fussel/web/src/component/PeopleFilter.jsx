import { useCallback, useEffect, useRef, useState } from 'react';
import Icon from './Icon';

// The people to list: those matching the search, with the selected ones first
function listedPeople(people, search, selected) {
  const query = search.toLowerCase();
  const matching = Object.keys(people)
    .map((slug) => ({ slug, name: people[slug].name, src: people[slug].src }))
    .sort((a, b) => a.name.localeCompare(b.name))
    .filter((person) => !query || person.name.toLowerCase().includes(query));
  return [
    ...matching.filter((person) => selected.includes(person.slug)),
    ...matching.filter((person) => !selected.includes(person.slug))
  ];
}

// A dropdown to pick people to filter photos by. people is the people_data
// object, selected the slugs of the picked people, onToggle(slug) picks or unpicks one.
export default function PeopleFilter({ people, selected, onToggle }) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');
  const rootRef = useRef(null);

  const close = useCallback(() => {
    setOpen(false);
    setSearch('');
  }, []);

  // Close when clicking outside the dropdown
  useEffect(() => {
    const onDocumentClick = (e) => {
      if (rootRef.current && !rootRef.current.contains(e.target)) {
        close();
      }
    };
    document.addEventListener('click', onDocumentClick);
    return () => document.removeEventListener('click', onDocumentClick);
  }, [close]);

  const onKeyDown = (e) => {
    if (e.key === 'Escape' && open) {
      e.stopPropagation();
      close();
      rootRef.current?.querySelector('.people-filter-trigger')?.focus();
    }
  };

  const results = listedPeople(people, search, selected);

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: only catches Escape from the controls inside
    <div ref={rootRef} className="people-filter-dropdown relative min-w-[200px]" onKeyDown={onKeyDown}>
      <button
        type="button"
        className="people-filter-trigger btn btn-sm btn-ghost w-full justify-between border border-base-300 bg-base-100 font-normal text-base-content hover:border-base-content/30 hover:bg-base-200/60"
        aria-expanded={open}
        onClick={(e) => {
          e.stopPropagation();
          setOpen(!open);
          setSearch('');
        }}
      >
        <span className="truncate">
          {selected.length === 0
            ? 'Select people...'
            : `${selected.length} ${selected.length === 1 ? 'person' : 'people'} selected`}
        </span>
        <span className="ml-2 text-xs text-base-content/60">
          <Icon name={`chevron-${open ? 'up' : 'down'}`} />
        </span>
      </button>

      {open && (
        // biome-ignore lint/a11y/noStaticElementInteractions lint/a11y/useKeyWithClickEvents: the click only stops the page-level outside-click handler
        <div
          className="people-filter-dropdown-menu absolute left-0 right-0 top-full z-40 mt-1.5 flex max-h-72 min-w-[230px] flex-col overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-lg"
          tabIndex={-1}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="people-filter-search border-b border-base-300/80 p-2">
            <input
              type="text"
              className="input input-sm input-bordered w-full bg-base-100 text-base-content"
              placeholder="Search people..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              // biome-ignore lint/a11y/noAutofocus: the search box opens with the menu, so typing can start at once
              autoFocus
            />
          </div>
          <div className="max-h-60 overflow-y-auto py-1">
            {results.length === 0 ? (
              <div className="px-3 py-2 text-xs text-base-content/60">No matching people</div>
            ) : (
              results.map(({ slug, name, src }) => {
                const isSelected = selected.includes(slug);
                return (
                  <label
                    key={slug}
                    className={`people-filter-option flex cursor-pointer items-center gap-2.5 px-3 py-2 text-sm text-base-content transition-colors hover:bg-base-200/80 ${
                      isSelected ? 'is-selected bg-primary/10 font-medium' : ''
                    }`}
                  >
                    <input
                      type="checkbox"
                      className="checkbox checkbox-xs checkbox-primary"
                      checked={isSelected}
                      onChange={() => onToggle(slug)}
                    />
                    {src && (
                      <img
                        src={src}
                        alt=""
                        className="h-6 w-6 shrink-0 rounded-full object-cover ring-1 ring-base-300"
                        aria-hidden="true"
                      />
                    )}
                    <span className="truncate">{name}</span>
                  </label>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
