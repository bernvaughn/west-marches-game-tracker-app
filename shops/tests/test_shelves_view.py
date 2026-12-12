from django.test import Client, TestCase
from django.urls import reverse
from shops.models import Shop, ShopStock
from items.models import Item, ItemTag
from accounts.models import User, Club
from django.urls import reverse_lazy


class ShelvesViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="test@example.com", password="testpass")
        self.club = Club.objects.create(name="Test Club")
        self.shop = Shop.objects.create(club=self.club, name='Test Shop')
        self.item1 = Item.objects.create(name='Test Item 1', shop=self.shop)
        self.item2 = Item.objects.create(name='Test Item 2', shop=self.shop)
        self.tag1 = ItemTag.objects.create(name='tag1')
        self.tag2 = ItemTag.objects.create(name='tag2')
        self.item1.tags.add(self.tag1)
        self.item2.tags.add(self.tag2)
        self.stock1 = ShopStock.objects.create(shop=self.shop, item=self.item1, quantity=5)
        self.stock2 = ShopStock.objects.create(shop=self.shop, item=self.item2, quantity=3)

    def test_shelves_view_default(self):
        self.client.login(username='testuser', password='testpass')
        response = self.client.get(reverse('shops:browse', args=['testclub']))
        self.assertEqual(response.status_code, 200)
        # Should contain shelves markup
        self.assertContains(response, 'wm-shelf-department')
        self.assertContains(response, 'General')
        self.assertContains(response, 'In stock: 5')
        self.assertContains(response, 'In stock: 3')

    def test_shelves_view_with_query(self):
        self.client.login(username='testuser', password='testpass')
        response = self.client.get(reverse('shops:browse', args=['testclub']) + '?view=shelves')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'wm-shelf-department')

    def test_shelves_view_with_invalid_query(self):
        self.client.login(username='testuser', password='testpass')
        response = self.client.get(reverse('shops:browse', args=['testclub']) + '?view=junk')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'wm-shelf-department')

    def test_shelves_view_no_items(self):
        self.shop.delete()
        self.client.login(username='testuser', password='testpass')
        response = self.client.get(reverse('shops:browse', args=['testclub']))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Nothing in stock right now.')