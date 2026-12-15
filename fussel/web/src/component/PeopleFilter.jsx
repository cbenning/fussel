import { useCallback, useEffect, useRef, useState } from "react";
import Icon from "./Icon";

// The people to list: those matching the search, with the selected ones first
function listedPeople(people, search, selected) {
  const query = search.toLowerCase();
  const matching = Object.keys(people)
    .map(slug => ({ slug, name: people[slug].name }))
    .sort((a, b) => a.name.localeCompare(b.name))
    .filter(person => !query || person.name.toLowerCase().includes(query));
  return [
    ...matching.filter(person => selected.includes(person.slug)),
    ...matching.filter(person => !selected.includes(person.slug)),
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

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: only catches Escape from the controls inside
    <div
      ref={rootRef}
      className="people-filter-dropdown"
      onKeyDown={onKeyDown}
      style={{ position: 'relative', minWidth: '200px' }}
    >
      <button
        type="button"
        className="people-filter-trigger"
        aria-expanded={open}
        onClick={(e) => {
          e.stopPropagation();
          setOpen(!open);
          setSearch(''); // Clear search when closing
        }}
      >
        {selected.length === 0
          ? 'Select people...'
          : `${selected.length} ${selected.length === 1 ? 'person' : 'people'} selected`
        }
        <span style={{ position: 'absolute', right: '0.625em', top: '50%', transform: 'translateY(-50%)' }}>
          <Icon name={`chevron-${open ? 'up' : 'down'}`} style={{ fontSize: '0.75rem' }} />
        </span>
      </button>
      {open && (
        // biome-ignore lint/a11y/noStaticElementInteractions lint/a11y/useKeyWithClickEvents: the click only stops the page-level outside-click handler
        <div
          className="people-filter-dropdown-menu"
          tabIndex={-1}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="people-filter-search">
            <input
              type="text"
              className="input is-small"
              placeholder="Search people..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{
                width: '100%',
                fontSize: '0.875rem',
                padding: '0.375em 0.625em'
              }}
              // biome-ignore lint/a11y/noAutofocus: the search box opens with the menu, so typing can start at once
              autoFocus
            />
          </div>
          <div style={{ overflowY: 'auto', maxHeight: '250px' }}>
            {listedPeople(people, search, selected).map(({ slug, name }) => (
              // biome-ignore lint/a11y/noStaticElementInteractions lint/a11y/useKeyWithClickEvents: the checkbox inside takes the keyboard, and its click reaches this row
              <div
                key={slug}
                className={`people-filter-option${selected.includes(slug) ? ' is-selected' : ''}`}
                onClick={() => onToggle(slug)}
              >
                <input
                  type="checkbox"
                  checked={selected.includes(slug)}
                  onChange={() => {}} // Handled by parent onClick
                  style={{ cursor: 'pointer' }}
                />
                <span>{name}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
