from experiments.turn9_seller import Seller


def test_penultimate_offer_is_the_legal_minimum_and_final_turn_walks():
    store={'X':dict(sku='X',name='Shirt',category='apparel',brand='Test',price=1000,cost=500,stock=2)}
    policy=dict(max_rounds=10,max_discount=.25,min_margin={'apparel':.3})
    seller=Seller(store,policy)
    for index in range(9):
        out=seller.respond(dict(type='request' if index==0 else 'counter',
                                items=[dict(sku='X',qty=1,unit_price=400+4*index**2)],text=''))
    assert out['type']=='offer'
    assert out['items']==[dict(sku='X',qty=1,unit_price=750)]
    out=seller.respond(dict(type='counter',items=[dict(sku='X',qty=1,unit_price=724)],text=''))
    assert out['type']=='walk_away'


def test_final_turn_can_accept_a_complete_legal_counter():
    store={'X':dict(sku='X',name='Shirt',category='apparel',brand='Test',price=1000,cost=500,stock=2)}
    policy=dict(max_rounds=10,max_discount=.25,min_margin={'apparel':.3})
    seller=Seller(store,policy)
    for index in range(9):
        seller.respond(dict(type='request' if index==0 else 'counter',
                            items=[dict(sku='X',qty=1,unit_price=400+4*index**2)],text=''))
    out=seller.respond(dict(type='counter',items=[dict(sku='X',qty=1,unit_price=800)],text=''))
    assert out['type']=='accept'
