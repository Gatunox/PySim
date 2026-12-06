from abc import ABC, abstractmethod

class Element(ABC):

    @abstractmethod
    def get_value(self):
        """This return the actual element value formated to be added to the messge"""
    
    @abstractmethod
    def show_element(self):
        """This prints the element content"""

    @abstractmethod
    def validate_element(self):
        """This validates the elemnent accoriding to the provided data"""

    @abstractmethod
    def get_number( self ):
        """This returns the element number"""

    @abstractmethod
    def get_data_type( self ):
        """This returns the element data type"""

    @abstractmethod
    def get_length_type( self ):
        """This returns the element legnth type"""

    @abstractmethod
    def get_length( self ):
        """This returns the element length"""



class ElementFactory(ABC):
     
     def get_element( self,
                      element_number: int = None,
                      name: str = None,
                      data_type: str = None,
                      length_type: str = None,
                      lenght: int = None,
                      offset: int = None,
                      value: str = None ) -> Element:
        """This returns a new element based on the number"""




#class MDSElementFactory(ABC):
#     
#     def get_data_element(self, element_number: int ) -> Element:
#        """This returns a new element based on the number"""
#
#class BNETElementFactory(ABC):
#     
#     def get_data_element(self, element_number: int ) -> Element:
#        """This returns a new element based on the number"""