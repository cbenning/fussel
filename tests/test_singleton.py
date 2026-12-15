"""Tests for the Singleton base of Config, Site, Albums, People and Photos."""

import pytest

from fussel.generator.albums import Albums
from fussel.generator.config import Config
from fussel.generator.generate import Photos, Site
from fussel.generator.people import People
from fussel.generator.singleton import Singleton

SINGLETONS = (Config, Site, Albums, People, Photos)


@pytest.mark.parametrize("cls", SINGLETONS)
def test_every_gallery_state_class_is_a_singleton(cls):
    assert issubclass(cls, Singleton)


class Counter(Singleton):
    made = 0

    def _setup(self):
        type(self).made += 1
        self.value = "ready"


@pytest.fixture(autouse=True)
def _forget_counter():
    Counter._instance = None
    Counter.made = 0


def test_direct_construction_is_refused():
    with pytest.raises(RuntimeError, match="Call instance\\(\\) instead"):
        Counter()


def test_instance_is_made_once_and_set_up():
    first = Counter.instance()

    assert Counter.instance() is first
    assert first.value == "ready"
    assert Counter.made == 1


def test_a_forgotten_instance_is_made_again():
    first = Counter.instance()
    Counter._instance = None

    assert Counter.instance() is not first
    assert Counter.made == 2


def test_classes_do_not_share_an_instance():
    class Other(Singleton):
        pass

    assert Counter.instance() is not Other.instance()
    assert type(Other.instance()) is Other
