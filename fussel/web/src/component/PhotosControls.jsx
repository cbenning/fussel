import { people_data } from '../gallery.js';
import PeopleFilter from './PeopleFilter';

// The date order and people filter above the photos view.
// selectedPeople holds the slugs of the people to filter by.
export default function PhotosControls({
  sortOrder,
  onSortOrderChange,
  selectedPeople,
  onTogglePerson,
  onClearPeople
}) {
  const hasPeople = people_data && Object.keys(people_data).length > 0;

  return (
    <div className="photos-controls mb-5 flex flex-wrap items-center gap-2.5 rounded-box border border-base-300/80 bg-base-100 px-3.5 py-2.5 shadow-xs">
      <fieldset className="join border-0 p-0" aria-label="Date order">
        <button
          type="button"
          className={`btn btn-sm join-item ${sortOrder === 'desc' ? 'btn-primary border border-primary' : 'btn-ghost border border-base-300'}`}
          aria-pressed={sortOrder === 'desc'}
          onClick={() => onSortOrderChange('desc')}
        >
          Newest first
        </button>
        <button
          type="button"
          className={`btn btn-sm join-item ${sortOrder === 'asc' ? 'btn-primary border border-primary' : 'btn-ghost border border-base-300'}`}
          aria-pressed={sortOrder === 'asc'}
          onClick={() => onSortOrderChange('asc')}
        >
          Oldest first
        </button>
      </fieldset>

      {hasPeople && <PeopleFilter people={people_data} selected={selectedPeople} onToggle={onTogglePerson} />}

      {selectedPeople.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          {selectedPeople.map((slug) => {
            const person = people_data?.[slug];
            const name = person?.name || slug;
            return (
              <button
                key={slug}
                type="button"
                onClick={() => onTogglePerson(slug)}
                className="badge border-primary/30 bg-primary/10 text-base-content gap-1.5 py-3 pl-1.5 pr-2.5 text-xs font-medium cursor-pointer transition-opacity hover:opacity-80"
                title={`Remove ${name} filter`}
              >
                {person?.src && (
                  <img src={person.src} alt="" className="h-4 w-4 rounded-full object-cover" aria-hidden="true" />
                )}
                <span>{`${name} ×`}</span>
              </button>
            );
          })}
          <button type="button" className="btn btn-ghost btn-xs text-base-content/85" onClick={onClearPeople}>
            Clear filter
          </button>
        </div>
      )}
    </div>
  );
}
