import unittest
from infer import project
class ProjectionTests(unittest.TestCase):
    m=dict(lat=13,lon=80,height=100,fx=1000,fy=1000,cx=500,cy=500,yaw=0,pitch=0,roll=0)
    def test_centre(self): self.assertEqual(project(self.m,500,500),(13,80))
    def test_east(self): self.assertGreater(project(self.m,600,500)[1],80)
    def test_horizon(self):
        with self.assertRaises(ValueError):project(dict(self.m,pitch=90),500,500)
if __name__=='__main__':unittest.main()
