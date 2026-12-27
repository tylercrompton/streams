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
