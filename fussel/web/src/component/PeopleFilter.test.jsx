import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import PeopleFilter from './PeopleFilter';

const PEOPLE = {
  zed: { name: 'Zed' },
  ada: { name: 'Ada' },
  cy: { name: 'Cy Adams' },
};

const show = (props = {}) => {
  const onToggle = vi.fn();
  const view = render(<PeopleFilter people={PEOPLE} selected={[]} onToggle={onToggle} {...props} />);
  return { onToggle, ...view };
};

const open = () => fireEvent.click(document.querySelector('.people-filter-trigger'));
const listed = () => [...document.querySelectorAll('.people-filter-option')].map((o) => o.textContent);

describe('PeopleFilter', () => {
  it('lists people alphabetically', () => {
    show();
    open();

    expect(listed()).toEqual(['Ada', 'Cy Adams', 'Zed']);
  });

  it('lists the selected people first', () => {
    show({ selected: ['zed'] });
    open();

    expect(listed()).toEqual(['Zed', 'Ada', 'Cy Adams']);
  });

  it('narrows the list by the search, ignoring case', () => {
    show();
    open();

    fireEvent.change(screen.getByPlaceholderText('Search people...'), { target: { value: 'ADA' } });

    expect(listed()).toEqual(['Ada', 'Cy Adams']);
  });

  it('says how many people are selected', () => {
    const { rerender } = show();
    expect(screen.getByText('Select people...')).toBeInTheDocument();

    rerender(<PeopleFilter people={PEOPLE} selected={['ada']} onToggle={() => {}} />);
    expect(screen.getByText('1 person selected')).toBeInTheDocument();

    rerender(<PeopleFilter people={PEOPLE} selected={['ada', 'zed']} onToggle={() => {}} />);
    expect(screen.getByText('2 people selected')).toBeInTheDocument();
  });

  it('toggles the person that is clicked, and stays open', () => {
    const { onToggle } = show();
    open();

    fireEvent.click(screen.getByText('Zed'));

    expect(onToggle).toHaveBeenCalledWith('zed');
    expect(document.querySelector('.people-filter-dropdown-menu')).not.toBeNull();
  });

  it('closes and clears the search when clicking outside', () => {
    show();
    open();
    fireEvent.change(screen.getByPlaceholderText('Search people...'), { target: { value: 'ada' } });

    fireEvent.click(document.body);
    open();

    expect(screen.getByPlaceholderText('Search people...')).toHaveValue('');
  });

  it('closes on Escape and returns focus to the button', () => {
    show();
    open();

    fireEvent.keyDown(document.querySelector('.people-filter-dropdown'), { key: 'Escape' });

    expect(document.querySelector('.people-filter-dropdown-menu')).toBeNull();
    expect(document.querySelector('.people-filter-trigger')).toHaveFocus();
  });

  it('stops listening for outside clicks when it unmounts', () => {
    const add = vi.spyOn(document, 'addEventListener');
    const remove = vi.spyOn(document, 'removeEventListener');
    const { unmount } = show();
    unmount();

    const listener = add.mock.calls.find(([type]) => type === 'click')[1];
    expect(remove).toHaveBeenCalledWith('click', listener);
    add.mockRestore();
    remove.mockRestore();
  });
});
