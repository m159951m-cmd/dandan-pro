import unittest,mobile
class Mobile(unittest.TestCase):
 def test_control(self):
    s='a'*32
    c=dict(id='b'*32,action='stop',bot='c'*12,session=s,expires=120)
    self.assertTrue(mobile.valid_cmd(c,s,100))
    for v in [dict(action='close'),dict(session='d'*32),dict(expires=100),dict(expires=161),dict(bot='*')]:
        self.assertFalse(mobile.valid_cmd(dict(c,**v),s,100))
    with self.assertRaises(ValueError):mobile.project('evil.example/')
 def test_privacy(self):
    b=dict(c=dict(name='봇',coin='ETH',tf='5m',lev=5,cap=50),archive=False,run=True,note='403 private',hist=[dict(d=1,end=100000,net=2,fees=.1,exit='익절 private')],pos=dict(d=-1,entry=15,mark=13,qty=2))
    data=mobile.summary({'a'*12:b},100,'paper',100001)
    self.assertNotIn('private',str(data));self.assertEqual(data['today'],2);self.assertEqual(data['bots'][0]['pnl'],4)
