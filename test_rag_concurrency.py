import asyncio

async def main():

    rag_state = {"count": 0}
    rag_lock = asyncio.Lock()

    async def reserve_rag_call(call_number):

        async with rag_lock:

            print(
                f"Request {call_number}: "
                f"Current count = {rag_state['count']}"
            )

            if rag_state["count"] >= 1:
                print(f"Request {call_number}: BLOCKED")
                return False

            rag_state["count"] += 1

            print(
                f"Request {call_number}: ALLOWED. "
                f"New count = {rag_state['count']}"
            )

            return True

    results = await asyncio.gather(
        reserve_rag_call(1),
        reserve_rag_call(2)
    )

    print("\nFinal results:", results)
    print("Final RAG count:", rag_state["count"])


if __name__ == "__main__":
    asyncio.run(main())