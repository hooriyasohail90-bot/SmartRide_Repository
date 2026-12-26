from core.models import RideRequest
from core.map import Map
from ds.doublylinkedlist import DoublyLinkedList


def greedy(requests: list[RideRequest], mapService: Map, vehicleCapacity: int) -> tuple[
    list[RideRequest],       # formed group
    DoublyLinkedList,        # final route
    float,                   # total distance
    list[RideRequest]        # remaining requests
]:
    if requests == []:
        return [], DoublyLinkedList(), 0.0,requests

    group = []

    totalDistance = 0.0
    initialRequest = None
    initialDistance = 0.0
    initialRoute: DoublyLinkedList | None = None

    # get the request that has valid route as initial request to compare with the other reuquests in the temporary list
    for request in requests:
        distance, route = mapService.get_route(request.pickup, request.dropoff)

        if distance is not None and request.seats_needed <= vehicleCapacity:

            initialRequest = request
            initialRoute = route
            initialDistance = distance
            break

    # if no request has valid route empty returned
    if initialRequest is None:
        return [], DoublyLinkedList(), 0.0,requests

    group.append(initialRequest)

    # removed from list to remove duplicate of request in making of group
    requests.remove(initialRequest)
    seats_needed = initialRequest.seats_needed
    if initialRoute is not None:
        listOfnodes = initialRoute.to_list()
    totalDistance += initialDistance

    # add requests into group until seats are filled
    while vehicleCapacity >= seats_needed:
        bestRequest = None
        bestRoute = None
        minimumDistance = float('inf')
        bestDistance = 0.0
        # request whose route already exists in the group request list and added to group
        withZeroDistanceRequest = []
        # with 0 distance will not be removed will be added temporary to this so loop is not affected
        # at end of loop these are removed from requests list

        for k in range(len(requests)):

            if vehicleCapacity >= seats_needed + requests[k].seats_needed:
                distance, passengerRoute = mapService.get_route(
                    requests[k].pickup, requests[k].dropoff)

                if distance is None:
                    continue

                passengerNodesList = passengerRoute.to_list()

                # CASE 1 if both pickup and dropoff exists in the request added in group it will be added to group after
                # checking the capacity and other factors
                if passengerNodesList[0] in listOfnodes and passengerNodesList[-1] in listOfnodes:
                    if listOfnodes.index(passengerNodesList[0]) < listOfnodes.index(passengerNodesList[-1]):
                        if vehicleCapacity >= seats_needed + requests[k].seats_needed:
                            group.append(requests[k])
                            withZeroDistanceRequest.append(requests[k])
                            seats_needed += requests[k].seats_needed
                            continue
               # CASE 3 check all possible combos for formation of group
                for i in range(len(listOfnodes) + 1):
                    pickupAddedRoute = listOfnodes.copy()
                    index = -1

                    if passengerNodesList[0] not in listOfnodes:
                        pickupAddedRoute.insert(i, passengerNodesList[0])

                    if passengerNodesList[0] in listOfnodes:
                        index = pickupAddedRoute.index(passengerNodesList[0])

                    if index != -1:
                        dropOffStartIndex = index
                    else:
                        dropOffStartIndex = i

                    for j in range(dropOffStartIndex + 1, len(pickupAddedRoute) + 1):

                        dropoffAddedRoute = pickupAddedRoute.copy()

                        if passengerNodesList[-1] not in listOfnodes:
                            dropoffAddedRoute.insert(j, passengerNodesList[-1])

                        if dropoffAddedRoute.index(passengerNodesList[-1]) < dropoffAddedRoute.index(passengerNodesList[0]):
                            continue

                        proposedDistance = 0.0
                        isValid = True
                        for l in range(len(dropoffAddedRoute) - 1):
                            vertexDistance, _ = mapService.get_route(
                                dropoffAddedRoute[l]["name"], dropoffAddedRoute[l + 1]["name"])
                            if vertexDistance is None:
                                isValid = False
                                break
                            proposedDistance += vertexDistance

                        if isValid:
                            extraDistance = proposedDistance - totalDistance

                            if extraDistance < minimumDistance:
                                minimumDistance = extraDistance
                                bestRoute = dropoffAddedRoute
                                bestRequest = requests[k]
                                bestDistance = proposedDistance

                                # CASE 4 if dropoff exist

                        if passengerNodesList[-1] in listOfnodes:
                            break

                    # CASE 2 if pickup exists only check dropoff possible combos
                    if index != -1:
                        break

        for request in withZeroDistanceRequest:
            if request in requests:
                requests.remove(request)

        if bestRoute is None or bestRequest is None:
            break
        if seats_needed + bestRequest.seats_needed <= vehicleCapacity:
            group.append(bestRequest)
            listOfnodes = bestRoute
            totalDistance = bestDistance
            seats_needed += bestRequest.seats_needed
            requests.remove(bestRequest)

    finalRoute = DoublyLinkedList()
    for node in listOfnodes:
        finalRoute.insertAtEnd(node)

    return group, finalRoute, totalDistance,requests
