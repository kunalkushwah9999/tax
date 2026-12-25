CXX := g++
CXXFLAGS := -std=c++20 -O3 -Wall -Wextra -Werror -pedantic -fno-exceptions
TARGET := tax_engine

.PHONY: all clean asan test

all: $(TARGET)

$(TARGET): tax_engine.cpp
	$(CXX) $(CXXFLAGS) -o $(TARGET) tax_engine.cpp

asan: tax_engine.cpp
	$(CXX) -std=c++20 -O1 -g -Wall -Wextra -Werror -pedantic -fno-exceptions -fsanitize=address,undefined -fno-omit-frame-pointer -o $(TARGET)_asan tax_engine.cpp

test: all
	python3 -I -B ../tests/fuzz_asan.py
	python3 -I -B -m unittest discover -s ../tests -p "test*.py"

clean:
	rm -f $(TARGET) $(TARGET)_asan
