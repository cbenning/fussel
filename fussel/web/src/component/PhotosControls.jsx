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
  return (
    <div className="photos-controls field is-grouped is-grouped-multiline" style={{ marginBottom: '20px' }}>
      <div className="field">
        <label className="label" htmlFor="photos-date-order" style={{ fontSize: '0.85rem', marginBottom: '0.25rem' }}>
          Date order
        </label>
        <div className="control">
          <div className="select is-small">
            <select id="photos-date-order" value={sortOrder} onChange={(e) => onSortOrderChange(e.target.value)}>
              <option value="desc">Newest first</option>
              <option value="asc">Oldest first</option>
            </select>
          </div>
        </div>
      </div>
      {people_data && Object.keys(people_data).length > 0 && (
        <div className="field">
          <div className="label" style={{ fontSize: '0.85rem', marginBottom: '0.25rem' }}>
            Filter by people
          </div>
          <div className="control">
            <PeopleFilter people={people_data} selected={selectedPeople} onToggle={onTogglePerson} />
          </div>
        </div>
      )}
      {selectedPeople.length > 0 && (
        <div className="field is-align-self-flex-end">
          <div className="control">
            <button type="button" className="button is-small is-light" onClick={onClearPeople}>
              Clear filter
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
