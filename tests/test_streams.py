# This file is part of Streams.
#
# Streams is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the
# Free Software Foundation, either version 3 of the License, or (at
# your option) any later version.
#
# Streams is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Streams.  If not, see <https://www.gnu.org/licenses/>.

"""Exercise lazy traversal and the ends of finite streams."""

import unittest
from itertools import count
from operator import add
from unittest.mock import Mock

from streams import DoublyLinkedStream, SinglyLinkedStream, thunk_init


class SinglyLinkedStreamTests(unittest.TestCase):
    """Test operations supported by both kinds of stream."""

    stream = SinglyLinkedStream

    def test_empty_iterable(self):
        self.assertIsNone(self.stream.from_iterable([]))

    def test_traversals_share_a_single_iterator(self):
        source = iter(range(4))
        head = self.stream.from_iterable(source)
        left, right = iter(head), iter(head)
        self.assertEqual(next(left), 0)
        self.assertEqual(next(left), 1)
        self.assertEqual(list(right), [0, 1, 2, 3])
        self.assertEqual(list(left), [2, 3])

    def test_terminal_thunk_is_lazy_and_cached(self):
        end = Mock(return_value=None)
        head = self.stream(0, end)
        self.assertEqual(head.value, 0)
        self.assertIn(0, head)
        end.assert_not_called()
        self.assertIsNone(head.next)
        self.assertIsNone(head.next)
        end.assert_called_once_with()

    def test_value_update_is_visible_to_other_traversals(self):
        head = self.stream.from_iterable([1, 2])
        head.next.value = 5
        self.assertEqual(list(head), [1, 5])

    def test_disabled_memoization(self):
        head = self.stream.from_iterable(range(5), does_memoize=False)
        self.assertFalse(head.does_memoize)
        second = head.next
        self.assertFalse(second.does_memoize)
        self.assertEqual(second.next.value, 2)
        self.assertEqual(second.next.value, 3)

    def test_index_and_membership(self):
        head = self.stream.from_iterable([None, 0, 1])
        self.assertIsNone(head[0])
        self.assertIn(1, head)
        self.assertNotIn(2, head)
        with self.assertRaises(IndexError):
            head[3]
        with self.assertRaises(IndexError):
            head[-1]

    def test_slice_bounds(self):
        head = self.stream.from_iterable(range(6))
        self.assertEqual(list(head[3:5]), [3, 4])
        self.assertEqual(list(head[1:6:2]), [1, 3, 5])
        self.assertIsNone(head[2:2])
        self.assertIsNone(head[:0:2])
        with self.assertRaises(IndexError):
            list(head[:7])

    def test_slice_stops_before_evaluating_next_node(self):
        head = self.stream(0, lambda: self.fail('read past slice'))
        self.assertEqual(list(head[:1]), [0])
        self.assertIsNone(head[1:1])

    def test_invalid_slices(self):
        head = self.stream.from_iterable(count())
        for key in (slice(-1, 3), slice(-1), slice(2, 1), slice(0, 0, 0)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                head[key]

    def test_filter(self):
        head = self.stream.from_iterable([0, 1, 0, 2])
        self.assertEqual(list(head.filter()), [1, 2])
        self.assertEqual(list(head.filter(lambda x: x == 1)), [1])
        self.assertIsNone(head.filter(lambda x: x > 2))

    def test_map_stops_at_shortest_stream(self):
        left = self.stream.from_iterable([1, 2])
        right = self.stream.from_iterable(count(10))
        mapped = self.stream.map(add, left, right)
        self.assertEqual(list(mapped), [11, 13])

    def test_map_leaves_later_inputs_alone_after_exhaustion(self):
        left = self.stream.from_iterable([1])
        right = self.stream(10, lambda: self.fail('read past first input'))
        self.assertEqual(list(self.stream.map(add, left, right)), [11])

    def test_transformations_without_memoization(self):
        head = self.stream.from_iterable(range(5), does_memoize=False)
        filtered = head.filter()
        mapped = self.stream.map(str, filtered, does_memoize=False)
        self.assertFalse(mapped.does_memoize)
        self.assertEqual(list(mapped[::2]), ['1', '3'])

    def test_self_referential_stream(self):
        stream = self.stream
        fib = stream(
            0, lambda: stream(1, lambda: stream.map(add, fib, fib.next))
        )
        self.assertEqual(list(fib[:8]), [0, 1, 1, 2, 3, 5, 8, 13])


class DoublyLinkedStreamTests(SinglyLinkedStreamTests):
    """Test traversal in both directions."""

    stream = DoublyLinkedStream

    def test_previous_and_negative_index(self):
        head = self.stream.from_iterable('abc')
        self.assertIsNone(head.previous)
        self.assertIs(head.next.previous, head)
        self.assertEqual(head.next[-1], 'a')
        self.assertIn('a', head.next)

    def test_reverse_from_middle(self):
        middle = self.stream.from_iterable('abc').next
        backward = reversed(middle)
        self.assertEqual(list(backward), ['b', 'a'])
        self.assertEqual(backward.previous.value, 'c')
        self.assertIs(backward.next.previous, backward)

    def test_stepped_links(self):
        head = self.stream.from_iterable(range(6))
        even = head[:6:2]
        self.assertEqual(list(reversed(even.next.next)), [4, 2, 0])
        self.assertIs(even.next.previous, even)

    def test_mapped_links(self):
        middle = self.stream.from_iterable([1, 2, 3]).next
        mapped = self.stream.map(str, middle)
        self.assertEqual(list(reversed(mapped)), ['2', '1'])
        self.assertIs(mapped.previous.next, mapped)
        self.assertIs(mapped.next.previous, mapped)

    def test_filtered_links(self):
        middle = self.stream.from_iterable([1, 0, 2, 0, 3]).next.next
        filtered = middle.filter()
        self.assertEqual(list(reversed(filtered)), [2, 1])
        self.assertEqual(list(filtered), [2, 3])
        self.assertIs(filtered.previous.next, filtered)
        self.assertIs(filtered.next.previous, filtered)


class ThunkInitTests(unittest.TestCase):
    """Test deferred initialization."""

    def test_initializes_each_result_on_demand(self):
        create = Mock(side_effect=list)
        wrapped = thunk_init(create, lambda result: result.append(1))
        create.assert_not_called()
        first = wrapped()
        self.assertEqual(first, [1])
        self.assertIsNot(wrapped(), first)
        self.assertEqual(create.call_count, 2)
